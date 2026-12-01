package main

import (
	"database/sql"
	"errors"
	"net/http"
	"net/mail"
	"strings"
	"time"
)

type userInput struct {
	Name               string  `json:"name"`
	Email              string  `json:"email"`
	WeightKg           float64 `json:"weight_kg"`
	DailyCalorieTarget float64 `json:"daily_calorie_target"`
}

type user struct {
	ID int64 `json:"id"`
	userInput
	CreatedAt time.Time `json:"created_at"`
}

func (a api) createUser(w http.ResponseWriter, r *http.Request) {
	var input userInput
	if !readJSON(w, r, &input) {
		return
	}
	input.Name = strings.TrimSpace(input.Name)
	input.Email = strings.TrimSpace(input.Email)
	address, err := mail.ParseAddress(input.Email)
	if input.Name == "" || err != nil || address.Address != input.Email ||
		input.WeightKg <= 0 || input.DailyCalorieTarget <= 0 {
		writeError(w, http.StatusBadRequest, "name, valid email, positive weight_kg and positive daily_calorie_target are required")
		return
	}

	created := user{userInput: input}
	err = a.db.QueryRowContext(r.Context(), `
		INSERT INTO users (name, email, weight_kg, daily_calorie_target)
		VALUES (?, ?, ?, ?)
		ON CONFLICT(email) DO NOTHING
		RETURNING id, created_at`,
		input.Name, input.Email, input.WeightKg, input.DailyCalorieTarget,
	).Scan(&created.ID, &created.CreatedAt)
	if errors.Is(err, sql.ErrNoRows) {
		writeError(w, http.StatusConflict, "email is already registered")
		return
	}
	if err != nil {
		internalError(w, "insert user", err)
		return
	}
	writeJSON(w, http.StatusCreated, created)
}

func (a api) listUsers(w http.ResponseWriter, r *http.Request) {
	rows, err := a.db.QueryContext(r.Context(), `
		SELECT id, name, email, weight_kg, daily_calorie_target, created_at
		FROM users ORDER BY id`)
	if err != nil {
		internalError(w, "query users", err)
		return
	}
	defer rows.Close()

	users := []user{}
	for rows.Next() {
		var u user
		if err := rows.Scan(&u.ID, &u.Name, &u.Email, &u.WeightKg, &u.DailyCalorieTarget, &u.CreatedAt); err != nil {
			internalError(w, "scan user", err)
			return
		}
		users = append(users, u)
	}
	if err := rows.Err(); err != nil {
		internalError(w, "read users", err)
		return
	}
	writeJSON(w, http.StatusOK, users)
}
