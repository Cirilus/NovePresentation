FROM dxflrs/garage:v2.1.0 AS garage-binary

FROM alpine:3.20

COPY --from=garage-binary /garage /garage
RUN apk add --no-cache ca-certificates
