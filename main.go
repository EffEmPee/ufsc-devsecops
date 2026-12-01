package main

import (
	"context"
	"errors"
	"log"
	"net/http"
	"os"
	"time"
)

func main() {
	if err := run(); err != nil {
		log.Fatal(err)
	}
}

func run() error {
	path := os.Getenv("DB_PATH")
	if path == "" {
		path = "data/endurance.db"
	}

	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	db, err := openDatabase(ctx, path)
	cancel()
	if err != nil {
		return err
	}
	defer db.Close()

	server := &http.Server{
		Addr:              ":8080",
		Handler:           newHandler(db),
		ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout:       10 * time.Second,
		WriteTimeout:      15 * time.Second,
		IdleTimeout:       time.Minute,
	}
	log.Printf("EnduranceFuel API em http://%s", server.Addr)
	if err := server.ListenAndServe(); !errors.Is(err, http.ErrServerClosed) {
		return err
	}
	return nil
}
