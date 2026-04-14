#!/usr/bin/env node

const fs = require("fs");
const path = require("path");

const repoRoot = path.resolve(__dirname, "..");
const schemaPath = path.join(repoRoot, "schema", "kpi-library-schema.json");
const catalogPath = path.join(repoRoot, "catalogs", "problem-domains.json");
const kpiDir = path.join(repoRoot, "kpis");

function readJson(filePath) {
  return JSON.parse(fs.readFileSync(filePath, "utf8"));
}

function isStringArray(value) {
  return Array.isArray(value) && value.every((item) => typeof item === "string");
}

function validateRequiredFields(kpi, required, errors, fileName) {
  for (const field of required) {
    if (!(field in kpi)) {
      errors.push(`${fileName}: missing required field "${field}"`);
    }
  }
}

function validateTopLevelTypes(kpi, schema, errors, fileName) {
  const properties = schema.properties || {};

  for (const [field, definition] of Object.entries(properties)) {
    if (!(field in kpi)) {
      continue;
    }

    const value = kpi[field];

    if (definition.type === "string" && typeof value !== "string") {
      errors.push(`${fileName}: field "${field}" must be a string`);
    }

    if (definition.type === "array" && !Array.isArray(value)) {
      errors.push(`${fileName}: field "${field}" must be an array`);
    }

    if (field === "aliases" && Array.isArray(value) && !isStringArray(value)) {
      errors.push(`${fileName}: field "aliases" must contain only strings`);
    }

    if (
      (field === "problem_domains_associated" ||
        field === "problem_subdomains_associated") &&
      Array.isArray(value) &&
      !isStringArray(value)
    ) {
      errors.push(`${fileName}: field "${field}" must contain only strings`);
    }
  }
}

function validateRequiredInputs(kpi, allowedInputTypes, errors, fileName) {
  const inputs = kpi.required_inputs;

  if (!Array.isArray(inputs)) {
    return;
  }

  inputs.forEach((input, index) => {
    const prefix = `${fileName}: required_inputs[${index}]`;

    if (typeof input !== "object" || input === null || Array.isArray(input)) {
      errors.push(`${prefix} must be an object`);
      return;
    }

    if (!("name" in input)) {
      errors.push(`${prefix} is missing "name"`);
    } else if (typeof input.name !== "string") {
      errors.push(`${prefix}.name must be a string`);
    }

    if (!("type" in input)) {
      errors.push(`${prefix} is missing "type"`);
    } else if (typeof input.type !== "string") {
      errors.push(`${prefix}.type must be a string`);
    } else if (!allowedInputTypes.has(input.type)) {
      errors.push(`${prefix}.type "${input.type}" is not allowed`);
    }

    if ("role" in input && typeof input.role !== "string") {
      errors.push(`${prefix}.role must be a string`);
    }

    if ("aliases" in input && !isStringArray(input.aliases)) {
      errors.push(`${prefix}.aliases must contain only strings`);
    }
  });
}

function validateTransformations(kpi, allowedTransformations, errors, fileName) {
  const transformations = kpi.transformations;

  if (!Array.isArray(transformations)) {
    return;
  }

  transformations.forEach((transformation, index) => {
    if (typeof transformation !== "string") {
      errors.push(
        `${fileName}: transformations[${index}] must be a string`
      );
      return;
    }

    if (!allowedTransformations.has(transformation)) {
      errors.push(
        `${fileName}: transformations[${index}] "${transformation}" is not allowed`
      );
    }
  });
}

function validateExpression(kpi, errors, fileName) {
  const expression = kpi.expression;

  if (typeof expression !== "object" || expression === null || Array.isArray(expression)) {
    errors.push(`${fileName}: field "expression" must be an object`);
    return;
  }

  if (!("human_readable" in expression)) {
    errors.push(`${fileName}: expression is missing "human_readable"`);
  } else if (typeof expression.human_readable !== "string") {
    errors.push(`${fileName}: expression.human_readable must be a string`);
  } else if (expression.human_readable.trim() === "") {
    errors.push(`${fileName}: expression.human_readable must not be empty`);
  }
}

function validateDomainReferences(kpi, domainIds, subdomainDomainMap, errors, fileName) {
  const domains = Array.isArray(kpi.problem_domains_associated)
    ? kpi.problem_domains_associated
    : [];
  const subdomains = Array.isArray(kpi.problem_subdomains_associated)
    ? kpi.problem_subdomains_associated
    : [];

  for (const domainId of domains) {
    if (!domainIds.has(domainId)) {
      errors.push(`${fileName}: unknown domain "${domainId}"`);
    }
  }

  for (const subdomainId of subdomains) {
    if (!subdomainDomainMap.has(subdomainId)) {
      errors.push(`${fileName}: unknown subdomain "${subdomainId}"`);
      continue;
    }

    const parentDomainId = subdomainDomainMap.get(subdomainId);
    if (!domains.includes(parentDomainId)) {
      errors.push(
        `${fileName}: subdomain "${subdomainId}" belongs to "${parentDomainId}" but that domain is not listed`
      );
    }
  }

  for (const domainId of domains) {
    const hasSubdomainForDomain = subdomains.some(
      (subdomainId) => subdomainDomainMap.get(subdomainId) === domainId
    );

    if (!hasSubdomainForDomain) {
      errors.push(
        `${fileName}: domain "${domainId}" has no matching subdomain reference`
      );
    }
  }
}

function validateFilename(kpi, fileName, errors) {
  const expectedFileName = `${kpi.kpi_id}.json`;
  if (typeof kpi.kpi_id === "string" && fileName !== expectedFileName) {
    errors.push(
      `${fileName}: filename must match kpi_id, expected "${expectedFileName}"`
    );
  }
}

function validateDuplicateIds(kpi, seenIds, fileName, errors) {
  if (typeof kpi.kpi_id !== "string") {
    return;
  }

  if (seenIds.has(kpi.kpi_id)) {
    errors.push(`${fileName}: duplicate kpi_id "${kpi.kpi_id}"`);
    return;
  }

  seenIds.add(kpi.kpi_id);
}

function validateKpiFile(fileName, schema, catalog, seenIds) {
  const errors = [];
  const filePath = path.join(kpiDir, fileName);
  let kpi;

  try {
    kpi = readJson(filePath);
  } catch (error) {
    return [`${fileName}: invalid JSON - ${error.message}`];
  }

  if (typeof kpi !== "object" || kpi === null || Array.isArray(kpi)) {
    return [`${fileName}: KPI file must contain a single JSON object at the root`];
  }

  const allowedInputTypes = new Set(
    schema.properties.required_inputs.items.properties.type.enum
  );
  const allowedTransformations = new Set(
    schema.properties.transformations.items.enum
  );
  const domainIds = new Set(catalog.problem_domains.map((domain) => domain.id));
  const subdomainDomainMap = new Map(
    catalog.problem_subdomains.map((subdomain) => [subdomain.id, subdomain.domain_id])
  );

  validateRequiredFields(kpi, schema.required, errors, fileName);
  validateTopLevelTypes(kpi, schema, errors, fileName);
  validateRequiredInputs(kpi, allowedInputTypes, errors, fileName);
  validateTransformations(kpi, allowedTransformations, errors, fileName);
  validateExpression(kpi, errors, fileName);
  validateDomainReferences(kpi, domainIds, subdomainDomainMap, errors, fileName);
  validateFilename(kpi, fileName, errors);
  validateDuplicateIds(kpi, seenIds, fileName, errors);

  return errors;
}

function main() {
  const schema = readJson(schemaPath);
  const catalog = readJson(catalogPath);
  const seenIds = new Set();
  const errors = [];

  const files = fs
    .readdirSync(kpiDir)
    .filter((fileName) => fileName.endsWith(".json") && fileName !== "kpi-list.json")
    .sort();

  for (const fileName of files) {
    errors.push(...validateKpiFile(fileName, schema, catalog, seenIds));
  }

  if (errors.length > 0) {
    console.error(`Validation failed with ${errors.length} issue(s):`);
    for (const error of errors) {
      console.error(`- ${error}`);
    }
    process.exit(1);
  }

  console.log(`Validation passed for ${files.length} KPI file(s).`);
}

main();
