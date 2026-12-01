package main

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"net/url"
	"path/filepath"
	"strings"
	"testing"
)

func request(t *testing.T, handler http.Handler, method, path, body string, wantStatus int, result any) {
	t.Helper()
	req := httptest.NewRequest(method, path, strings.NewReader(body))
	if body != "" {
		req.Header.Set("Content-Type", "application/json")
	}
	res := httptest.NewRecorder()
	handler.ServeHTTP(res, req)
	if res.Code != wantStatus {
		t.Fatalf("%s %s returned %d, want %d. Body: %s", method, path, res.Code, wantStatus, res.Body)
	}
	if result != nil {
		if err := json.Unmarshal(res.Body.Bytes(), result); err != nil {
			t.Fatalf("decode response for %s %s: %v", method, path, err)
		}
	}
}

func TestRegistrationAndWorkouts(t *testing.T) {
	path := filepath.Join(t.TempDir(), "data", "endurance.db")
	db, err := openDatabase(context.Background(), path)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { db.Close() })
	handler := newHandler(db)

	var health map[string]string
	request(t, handler, http.MethodGet, "/health", "", http.StatusOK, &health)
	if health["status"] != "ok" {
		t.Fatalf("unexpected health response: %v", health)
	}

	var users []user
	request(t, handler, http.MethodGet, "/users", "", http.StatusOK, &users)
	if users == nil || len(users) != 0 {
		t.Fatalf("expected an empty users array, got %#v", users)
	}

	var ana, leo user
	const anaJSON = `{"name":"Ana","email":"ana@example.test","weight_kg":70,"daily_calorie_target":2400}`
	request(t, handler, http.MethodPost, "/users", anaJSON, http.StatusCreated, &ana)
	if ana.ID <= 0 || ana.CreatedAt.IsZero() || ana.Name != "Ana" || ana.Email != "ana@example.test" ||
		ana.WeightKg != 70 || ana.DailyCalorieTarget != 2400 {
		t.Fatalf("unexpected created user: %+v", ana)
	}
	request(t, handler, http.MethodPost, "/users", anaJSON, http.StatusConflict, nil)
	request(t, handler, http.MethodPost, "/users",
		`{"name":"Leo","email":"leo@example.test","weight_kg":80,"daily_calorie_target":2800}`,
		http.StatusCreated, &leo)
	request(t, handler, http.MethodGet, "/users", "", http.StatusOK, &users)
	if len(users) != 2 || users[0].ID != ana.ID || users[1].ID != leo.ID {
		t.Fatalf("unexpected users: %+v", users)
	}

	request(t, handler, http.MethodPost, "/workouts",
		`{"user_id":9999,"modality":"run","distance_km":10,"duration_min":60}`,
		http.StatusNotFound, nil)

	var run, bike, otherRun workout
	request(t, handler, http.MethodPost, "/workouts",
		fmt.Sprintf(`{"user_id":%d,"modality":"run","distance_km":10,"duration_min":60,"notes":"Longão"}`, ana.ID),
		http.StatusCreated, &run)
	if run.ID <= 0 || run.CreatedAt.IsZero() || run.UserID != ana.ID || run.Modality != "run" ||
		run.DistanceKm != 10 || run.DurationMin != 60 || run.Notes != "Longão" {
		t.Fatalf("unexpected created run: %+v", run)
	}
	assertMetrics(t, run.workoutMetrics, workoutMetrics{6, 30, 725.2})
	request(t, handler, http.MethodPost, "/workouts",
		fmt.Sprintf(`{"user_id":%d,"modality":"bike","distance_km":40,"duration_min":100}`, ana.ID),
		http.StatusCreated, &bike)
	assertMetrics(t, bike.workoutMetrics, workoutMetrics{2.5, 60, 1260})
	request(t, handler, http.MethodPost, "/workouts",
		fmt.Sprintf(`{"user_id":%d,"modality":"run","distance_km":5,"duration_min":25}`, leo.ID),
		http.StatusCreated, &otherRun)
	assertMetrics(t, otherRun.workoutMetrics, workoutMetrics{5, 30, 414.4})

	if err := db.Close(); err != nil {
		t.Fatal(err)
	}
	request(t, handler, http.MethodGet, "/health", "", http.StatusServiceUnavailable, nil)
	reopened, err := openDatabase(context.Background(), path)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { reopened.Close() })
	handler = newHandler(reopened)

	type expectedWorkout struct {
		created workout
		athlete string
		deficit float64
	}
	expectedRun := expectedWorkout{run, "Ana", 1674.8}
	expectedBike := expectedWorkout{bike, "Ana", 1140}
	expectedOtherRun := expectedWorkout{otherRun, "Leo", 2385.6}
	for _, tc := range []struct {
		name  string
		query string
		want  []expectedWorkout
	}{
		{"all", "", []expectedWorkout{expectedRun, expectedBike, expectedOtherRun}},
		{"modality", "?modality=run", []expectedWorkout{expectedRun, expectedOtherRun}},
		{"athlete", fmt.Sprintf("?user_id=%d", ana.ID), []expectedWorkout{expectedRun, expectedBike}},
		{"combined", fmt.Sprintf("?modality=run&user_id=%d", leo.ID), []expectedWorkout{expectedOtherRun}},
		{"no matches", fmt.Sprintf("?modality=bike&user_id=%d", leo.ID), nil},
		{"literal modality", "?modality=" + url.QueryEscape("runner's club"), nil},
	} {
		t.Run(tc.name, func(t *testing.T) {
			var items []workoutSummary
			request(t, handler, http.MethodGet, "/workouts"+tc.query, "", http.StatusOK, &items)
			if items == nil || len(items) != len(tc.want) {
				t.Fatalf("got %+v, want %d workouts", items, len(tc.want))
			}
			for i, want := range tc.want {
				got := items[i]
				if got.ID != want.created.ID || got.AthleteName != want.athlete {
					t.Fatalf("got workout %d for %q, want %d for %q", got.ID, got.AthleteName, want.created.ID, want.athlete)
				}
				if got.workoutInput != want.created.workoutInput || !got.CreatedAt.Equal(want.created.CreatedAt) {
					t.Fatalf("unexpected persisted workout details: %+v", got)
				}
				assertMetrics(t, got.workoutMetrics, want.created.workoutMetrics)
				assertFloat(t, "estimated_daily_deficit", got.EstimatedDailyDeficit, want.deficit)
			}
		})
	}
}

func TestRequestValidation(t *testing.T) {
	db, err := openDatabase(context.Background(), filepath.Join(t.TempDir(), "endurance.db"))
	if err != nil {
		t.Fatal(err)
	}
	defer db.Close()
	handler := newHandler(db)

	for _, tc := range []struct {
		name   string
		method string
		path   string
		body   string
	}{
		{"blank name", "POST", "/users", `{"name":" ","email":"ana@example.test","weight_kg":70,"daily_calorie_target":2400}`},
		{"invalid email", "POST", "/users", `{"name":"Ana","email":"invalid","weight_kg":70,"daily_calorie_target":2400}`},
		{"zero weight", "POST", "/users", `{"name":"Ana","email":"ana@example.test","weight_kg":0,"daily_calorie_target":2400}`},
		{"negative target", "POST", "/users", `{"name":"Ana","email":"ana@example.test","weight_kg":70,"daily_calorie_target":-1}`},
		{"multiple JSON values", "POST", "/users", `{} {}`},
		{"invalid workout athlete", "POST", "/workouts", `{"user_id":0,"modality":"run","distance_km":10,"duration_min":60}`},
		{"invalid modality", "POST", "/workouts", `{"user_id":1,"modality":"swim","distance_km":10,"duration_min":60}`},
		{"zero distance", "POST", "/workouts", `{"user_id":1,"modality":"run","distance_km":0,"duration_min":60}`},
		{"negative duration", "POST", "/workouts", `{"user_id":1,"modality":"run","distance_km":10,"duration_min":-1}`},
		{"invalid athlete filter", "GET", "/workouts?user_id=ana", ""},
	} {
		t.Run(tc.name, func(t *testing.T) {
			request(t, handler, tc.method, tc.path, tc.body, http.StatusBadRequest, nil)
		})
	}
}
