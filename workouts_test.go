package main

import (
	"math"
	"testing"
)

func TestCalculateWorkout(t *testing.T) {
	for _, tc := range []struct {
		modality string
		duration float64
		want     workoutMetrics
	}{
		{"run", 59, workoutMetrics{5.9, 30, 777}},
		{"run", 60, workoutMetrics{6, 30, 777}},
		{"bike", 61, workoutMetrics{6.1, 60, 337.5}},
	} {
		got := calculateWorkout(workoutInput{Modality: tc.modality, DistanceKm: 10, DurationMin: tc.duration}, 75)
		assertMetrics(t, got, tc.want)
	}
}

func assertMetrics(t *testing.T, got, want workoutMetrics) {
	t.Helper()
	assertFloat(t, "pace_min_km", got.PaceMinKm, want.PaceMinKm)
	assertFloat(t, "carbs_g_per_hour", got.CarbsGPerHour, want.CarbsGPerHour)
	assertFloat(t, "estimated_calories_burned", got.EstimatedCaloriesBurned, want.EstimatedCaloriesBurned)
}

func assertFloat(t *testing.T, field string, got, want float64) {
	t.Helper()
	if math.IsNaN(got) || math.Abs(got-want) > 1e-9 {
		t.Errorf("%s = %g, want %g", field, got, want)
	}
}
