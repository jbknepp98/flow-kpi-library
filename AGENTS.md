# AGENTS.md

## Purpose

Guide Codex to safely expand and maintain the KPI library.

## Core Rules

* Follow schema exactly
* Use IDs, not names, for references
* Do not introduce new input types
* Do not introduce new transformations
* Keep definitions to one sentence

## Allowed Input Types

* cumulative_quantity
* state_quantity
* instantaneous_quantity
* duration
* event_count
* timestamp

## Allowed Transformations

* delta
* rate
* rolling_avg
* sum
* avg
* min
* max

## File Rules

* One KPI per file
* Filename = kpi_id
* Avoid duplication

## Workflow

1. Read schema and catalogs
2. Add or update KPI
3. Validate structure
4. Ensure domain linkage is correct

## Validation Checklist

* All required fields present
* Inputs correctly typed
* Expression is valid
* Domains and subdomains exist

