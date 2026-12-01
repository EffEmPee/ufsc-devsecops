package main

import (
	"database/sql"
	"errors"
	"fmt"
	"math"
	"net/http"
	"net/url"
	"strconv"
	"time"
)

type workoutInput struct {
	UserID      int64   `json:"user_id"`
	Modality    string  `json:"modality"`
	DistanceKm  float64 `json:"distance_km"`
	DurationMin float64 `json:"duration_min"`
	Notes       string  `json:"notes"`
}

type workoutMetrics struct {
	PaceMinKm               float64 `json:"pace_min_km"`
	CarbsGPerHour           float64 `json:"carbs_g_per_hour"`
	EstimatedCaloriesBurned float64 `json:"estimated_calories_burned"`
}

type workout struct {
	ID int64 `json:"id"`
	workoutInput
	workoutMetrics
	CreatedAt time.Time `json:"created_at"`
}

type workoutSummary struct {
	workout
	AthleteName           string  `json:"athlete_name"`
	EstimatedDailyDeficit float64 `json:"estimated_daily_deficit"`
}

func calculateWorkout(input workoutInput, weightKg float64) workoutMetrics {
	caloriesPerKmKg := 1.036
	if input.Modality == "bike" {
		caloriesPerKmKg = 0.45
	}
	carbsPerHour := 30.0
	if input.DurationMin > 60 {
		carbsPerHour = 60
	}
	return workoutMetrics{
		PaceMinKm:               input.DurationMin / input.DistanceKm,
		CarbsGPerHour:           carbsPerHour,
		EstimatedCaloriesBurned: input.DistanceKm * weightKg * caloriesPerKmKg,
	}
}

func (a api) createWorkout(w http.ResponseWriter, r *http.Request) {
	var input workoutInput
	if !readJSON(w, r, &input) {
		return
	}
	if input.UserID <= 0 || (input.Modality != "run" && input.Modality != "bike") ||
		input.DistanceKm <= 0 || input.DurationMin <= 0 {
		writeError(w, http.StatusBadRequest, "positive user_id, modality run or bike, positive distance_km and positive duration_min are required")
		return
	}

	var weightKg float64
	err := a.db.QueryRowContext(r.Context(), "SELECT weight_kg FROM users WHERE id = ?", input.UserID).Scan(&weightKg)
	if errors.Is(err, sql.ErrNoRows) {
		writeError(w, http.StatusNotFound, "user not found")
		return
	}
	if err != nil {
		internalError(w, "query athlete weight", err)
		return
	}

	metrics := calculateWorkout(input, weightKg)
	if math.IsInf(metrics.PaceMinKm, 0) || math.IsInf(metrics.EstimatedCaloriesBurned, 0) {
		writeError(w, http.StatusBadRequest, "workout calculations exceed the numeric range")
		return
	}

	created := workout{workoutInput: input, workoutMetrics: metrics}
	err = a.db.QueryRowContext(r.Context(), `
		INSERT INTO workouts (user_id, modality, distance_km, duration_min, pace_min_km,
		                      carbs_g_per_hour, estimated_calories_burned, notes)
		VALUES (?, ?, ?, ?, ?, ?, ?, ?)
		RETURNING id, created_at`,
		input.UserID, input.Modality, input.DistanceKm, input.DurationMin, metrics.PaceMinKm,
		metrics.CarbsGPerHour, metrics.EstimatedCaloriesBurned, input.Notes,
	).Scan(&created.ID, &created.CreatedAt)
	if err != nil {
		internalError(w, "insert workout", err)
		return
	}
	writeJSON(w, http.StatusCreated, created)
}

func (a api) listWorkouts(w http.ResponseWriter, r *http.Request) {
	filters, err := url.ParseQuery(r.URL.RawQuery)
	if err != nil {
		writeError(w, http.StatusBadRequest, "invalid query string")
		return
	}

	var userID sql.NullInt64
	if filters.Has("user_id") {
		id, err := strconv.ParseInt(filters.Get("user_id"), 10, 64)
		if err != nil || id <= 0 {
			writeError(w, http.StatusBadRequest, "user_id must be a positive integer")
			return
		}
		userID = sql.NullInt64{Int64: id, Valid: true}
	}

	modality := filters.Get("modality")

	query := `
		SELECT w.id, w.user_id, w.modality, w.distance_km, w.duration_min,
		       w.pace_min_km, w.carbs_g_per_hour, w.estimated_calories_burned,
		       w.notes, w.created_at, u.name,
		       u.daily_calorie_target - w.estimated_calories_burned
		FROM workouts AS w
		JOIN users AS u ON u.id = w.user_id
		WHERE (?1 IS NULL OR w.user_id = ?1)`

	if modality != "" {
		query += fmt.Sprintf(" AND w.modality = '%s'", modality)
	}

	query += " ORDER BY w.id"

	rows, err := a.db.QueryContext(r.Context(), query, userID)

	if err != nil {
		internalError(w, "query workouts", err)
		return
	}
	defer rows.Close()

	workouts := []workoutSummary{}
	for rows.Next() {
		var item workoutSummary
		err := rows.Scan(&item.ID, &item.UserID, &item.Modality, &item.DistanceKm, &item.DurationMin,
			&item.PaceMinKm, &item.CarbsGPerHour, &item.EstimatedCaloriesBurned, &item.Notes,
			&item.CreatedAt, &item.AthleteName, &item.EstimatedDailyDeficit)
		if err != nil {
			internalError(w, "scan workout", err)
			return
		}
		workouts = append(workouts, item)
	}
	if err := rows.Err(); err != nil {
		internalError(w, "read workouts", err)
		return
	}
	writeJSON(w, http.StatusOK, workouts)
}
