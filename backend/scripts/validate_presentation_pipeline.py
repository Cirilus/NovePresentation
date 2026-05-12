from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from io import BytesIO

from fastapi import UploadFile
from loguru import logger
from pptx import Presentation
from pptx.util import Inches, Pt

from app.clients import HybridObjectStorageClient, QdrantSlideVectorStoreClient, SQLAlchemyDatabaseClient
from app.clients.security import hash_password
from app.core.logging import configure_logging
from app.domain.models import (
    AddSlideCommand,
    AddTextElementCommand,
    DeleteElementCommand,
    MoveElementCommand,
    SetGeometryCommand,
    SetShapeStyleCommand,
    SetTableCellTextCommand,
    SetTextCommand,
    SetTextStyleCommand,
)
from app.repositories import (
    AuditEventRepository,
    PresentationMetadataRepository,
    UserRepository,
)
from app.repositories import entities as _entities  # noqa: F401 - register SQLAlchemy metadata
from app.services.command_service import PresentationCommandService
from app.services.export_service import ExportFormat, ExportService
from app.services.exporters.pdf_exporter import PdfPresentationExporter
from app.services.parser.pptx_parser import PythonPptxParser
from app.services.presentation_service import PresentationService
from app.services.slide_matcher.embedder import SentenceTransformerEmbedder
from app.services.slide_matcher.projection import SlideSemanticProjector


def build_sample_pptx(title: str, body: str) -> bytes:
    presentation = Presentation()
    blank = presentation.slide_layouts[6]

    slide_one = presentation.slides.add_slide(blank)
    title_box = slide_one.shapes.add_textbox(Inches(0.6), Inches(0.5), Inches(11.8), Inches(0.8))
    title_frame = title_box.text_frame
    title_frame.text = title
    title_frame.paragraphs[0].font.size = Pt(32)
    title_frame.paragraphs[0].font.bold = True

    body_box = slide_one.shapes.add_textbox(Inches(0.8), Inches(1.7), Inches(8.4), Inches(1.4))
    body_box.text_frame.text = body

    slide_two = presentation.slides.add_slide(blank)
    notes_box = slide_two.shapes.add_textbox(Inches(1.0), Inches(1.2), Inches(7.6), Inches(1.2))
    notes_box.text_frame.text = "Second slide content"

    table_shape = slide_two.shapes.add_table(
        2,
        2,
        Inches(1.0),
        Inches(3.0),
        Inches(6.0),
        Inches(1.4),
    )
    table = table_shape.table
    table.cell(0, 0).text = "Metric"
    table.cell(0, 1).text = "Value"
    table.cell(1, 0).text = "Coverage"
    table.cell(1, 1).text = "80%"

    output = BytesIO()
    presentation.save(output)
    return output.getvalue()


async def validate_pipeline() -> None:
    configure_logging()
    database_client = SQLAlchemyDatabaseClient("sqlite+pysqlite:///:memory:")
    database_client.init_database()
    session_factory = database_client.session_factory

    users = UserRepository(session_factory)
    audit = AuditEventRepository(session_factory)
    presentations = PresentationMetadataRepository(session_factory)

    operator = users.ensure_user(
        username="validator",
        password_hash=hash_password("validator"),
        display_name="Validation Operator",
    )

    parser = PythonPptxParser()
    storage = HybridObjectStorageClient(
        endpoint_url=None,
        region_name="garage",
        access_key_id=None,
        secret_access_key=None,
        bucket_name="novabanner-validation",
        local_fallback_dir="/tmp/novabanner-validation-storage",
    )
    vector_store = QdrantSlideVectorStoreClient(
        url=None,
        collection_name="novabanner-validation",
        embedder=SentenceTransformerEmbedder(
            model_name="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
        ),
        projector=SlideSemanticProjector(
            max_elements_per_slide=64,
            max_element_text_chars=600,
        ),
    )

    service = PresentationService(
        repository=presentations,
        parser=parser,
        storage=storage,
        audit_repository=audit,
        vector_store=vector_store,
    )

    initial_binary = build_sample_pptx(title="NovaBanner Validation", body="Initial parsing round")
    upload = UploadFile(filename="validation.pptx", file=BytesIO(initial_binary))

    created = await service.create_from_upload(upload, owner_user_id=operator.id)
    assert created.version == 1
    assert len(created.slides) == 2
    assert created.slides[0].title is not None
    assert service.get_source_file(created.id) == initial_binary

    updated_binary = build_sample_pptx(title="NovaBanner Validation v2", body="Callback parsing round")
    updated = service.replace_from_binary(
        created.id,
        updated_binary,
        user_id=operator.id,
        reason="validation.update",
    )
    assert updated.version == 2
    assert service.get_source_file(created.id) == updated_binary

    command_service = PresentationCommandService(service)
    text_element = next(
        element
        for element in updated.slides[0].elements
        if element.kind == "text" and element.text.strip()
    )
    slide_two_text_element = next(
        element
        for element in updated.slides[1].elements
        if element.kind == "text" and element.text.strip()
    )
    slide_two_table_element = next(
        element
        for element in updated.slides[1].elements
        if element.kind == "table"
    )
    after_commands, command_results = command_service.apply_commands(
        presentation_id=created.id,
        commands=[
            SetTextCommand(
                type="set_text",
                slide_id="slide-1",
                element_id=text_element.id,
                text="Command API updated title",
            ),
            MoveElementCommand(
                type="move_element",
                slide_id="slide-1",
                element_id=text_element.id,
                x=0.12,
                y=0.1,
            ),
            SetGeometryCommand(
                type="set_geometry",
                slide_id="slide-1",
                element_id=text_element.id,
                x=0.1,
                y=0.08,
                width=0.78,
                height=0.16,
            ),
            SetShapeStyleCommand(
                type="set_shape_style",
                slide_id="slide-1",
                element_id=text_element.id,
                fill_color_hex="#EAF7F5",
                line_color_hex="#0F766E",
                line_width_pt=1.2,
            ),
            SetTextStyleCommand(
                type="set_text_style",
                slide_id="slide-1",
                element_id=text_element.id,
                font_size_pt=30,
                bold=True,
                color_hex="#0F766E",
            ),
            AddTextElementCommand(
                type="add_text_element",
                slide_id="slide-2",
                text="Generated by command layer",
                x=0.2,
                y=0.55,
                width=0.45,
                height=0.12,
                name="AI Notes",
            ),
            SetTableCellTextCommand(
                type="set_table_cell_text",
                slide_id="slide-2",
                element_id=slide_two_table_element.id,
                row=1,
                col=1,
                text="95%",
            ),
            DeleteElementCommand(
                type="delete_element",
                slide_id="slide-2",
                element_id=slide_two_text_element.id,
            ),
            AddSlideCommand(
                type="add_slide",
                title="Auto-generated summary slide",
            ),
        ],
        user_id=operator.id,
        reason="validation.commands",
    )
    assert len(command_results) == 9
    assert after_commands.version == 3
    assert any(
        element.text == "Command API updated title"
        for element in after_commands.slides[0].elements
        if element.kind == "text"
    )
    assert all(
        element.id != slide_two_text_element.id
        for element in after_commands.slides[1].elements
    )

    final_binary = service.get_source_file(created.id)
    final_presentation = Presentation(BytesIO(final_binary))
    table_shape_id = int(slide_two_table_element.id.split("-", 1)[1])
    final_slide_two = final_presentation.slides[1]
    final_table_shape = next(
        item for item in final_slide_two.shapes if int(item.shape_id) == table_shape_id
    )
    assert final_table_shape.has_table
    assert final_table_shape.table.cell(1, 1).text == "95%"

    export_service = ExportService(
        presentation_service=service,
        exporters={ExportFormat.PDF: PdfPresentationExporter()},
    )
    exported_pdf = export_service.export(created.id, ExportFormat.PDF)

    assert exported_pdf.filename.endswith(".pdf")
    assert exported_pdf.payload.startswith(b"%PDF")

    parsed_again = parser.parse(service.get_source_file(created.id))
    assert len(parsed_again.slides) == 3

    timestamp = datetime.now(timezone.utc).isoformat()
    logger.info(
        "Validation passed {}",
        {
            "time": timestamp,
            "presentation_id": created.id,
            "slides": len(after_commands.slides),
            "pdf_size_bytes": len(exported_pdf.payload),
            "version": after_commands.version,
            "commands_applied": len(command_results),
        },
    )


if __name__ == "__main__":
    asyncio.run(validate_pipeline())
