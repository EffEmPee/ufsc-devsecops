FROM golang:1.26.11-alpine AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY *.go ./
RUN CGO_ENABLED=0 go build -mod=readonly -trimpath -o /out/endurancefuel .

FROM alpine:latest
WORKDIR /app
COPY --from=build /out/endurancefuel /usr/local/bin/endurancefuel
ENV DB_PATH=/data/endurance.db
EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/endurancefuel"]
