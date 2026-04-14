# Flow Master KPI Library

## Purpose

This repository defines a universal KPI library for manufacturing and industrial operations.

## Goals

* Standardize KPI definitions
* Enable AI-driven KPI recommendation
* Support future mapping into Flow systems

## Principles

* KPIs must be universal, not industry-specific
* Keep definitions concise and consistent
* Separate KPI logic from implementation
* Use standardized input types and transformations

## Structure

* schema/: JSON schema definitions
* catalogs/: domains and subdomains
* kpis/: one KPI per file
* scripts/: validation tools

## Rules

* Use IDs for all relationships
* No equipment-specific logic
* No rollups or period comparisons
* Keep all fields short and consistent

## Validation

Run the validator from the repository root:

```bash
node scripts/validate-kpis.js
```
