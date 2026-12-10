//go:build tools

// Package samples pins the SDK packages the docs samples import, so
// `go mod tidy` keeps their dependencies in go.sum. check_server_samples.py
// copies only go.mod and go.sum, so this file never builds with a sample.
package samples

import (
	_ "github.com/schematichq/schematic-go"
	_ "github.com/schematichq/schematic-go/client"
	_ "github.com/schematichq/schematic-go/option"
)
