package main

import (
	"context"
	"errors"
	"path/filepath"
	"testing"

	"modernc.org/sqlite"
	sqlite3 "modernc.org/sqlite/lib"
)

func TestWorkoutForeignKey(t *testing.T) {
	ctx := context.Background()
	db, err := openDatabase(ctx, filepath.Join(t.TempDir(), "endurance.db"))
	if err != nil {
		t.Fatal(err)
	}
	defer db.Close()

	_, err = db.ExecContext(ctx, `
		INSERT INTO workouts (user_id, modality, distance_km, duration_min, pace_min_km,
		                      carbs_g_per_hour, estimated_calories_burned, notes)
		VALUES (1, 'run', 10, 60, 6, 30, 725.2, '')`)
	var sqliteError *sqlite.Error
	if !errors.As(err, &sqliteError) || sqliteError.Code() != sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY {
		t.Fatalf("expected SQLite to reject a workout without a user, got %v", err)
	}
}
