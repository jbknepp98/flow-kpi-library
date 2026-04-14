#!/usr/bin/env node
/**
 * Remap KPI subdomain associations from old IDs to new granular subdomain IDs.
 *
 * Strategy:
 * 1. Direct old→new mapping where there's a clear equivalent
 * 2. Keyword matching on KPI text fields (measures, definition, indicates)
 *    to assign the best new subdomains within each KPI's associated domains
 * 3. Each KPI gets 1-3 subdomains max (most specific wins)
 */

const fs = require("fs");
const path = require("path");

const catalogPath = path.join(__dirname, "..", "catalogs", "problem-domains.json");
const kpiDir = path.join(__dirname, "..", "kpis");

const catalog = JSON.parse(fs.readFileSync(catalogPath, "utf-8"));

// Build lookup: domain_id → [subdomain_ids]
const subsByDomain = {};
for (const sub of catalog.problem_subdomains) {
  if (!subsByDomain[sub.domain_id]) subsByDomain[sub.domain_id] = [];
  subsByDomain[sub.domain_id].push(sub.id);
}

// ─── Direct old→new mappings ────────────────────────────────────────────────
// These are 1:1 or 1:many replacements for the 10 orphaned subdomain IDs

const DIRECT_MAP = {
  too_much_wip: ["wip_exceeds_target"],
  miss_production_schedules: ["poor_schedule_adherence"],
  energy_consumption_too_high: ["excessive_energy_consumption", "high_energy_per_unit"],
  safety_incidents_or_compliance_risk_too_high: ["high_incident_rate", "low_compliance_rate"],
  issues_not_detected_quickly: ["low_data_availability", "inconsistent_kpis"],
  constraint_losses_limit_output: ["lost_throughput_due_to_constraint", "low_constraint_utilization"],
  handoff_or_dependency_delays_reduce_flow: ["handoff_delays_between_processes", "high_dependency_delay_rate"],
  degradation_signals_indicate_rising_failure_risk: ["performance_degrading_over_time", "low_asset_health_index"],
  response_to_operational_issues_is_too_slow: ["slow_time_to_detect", "slow_time_to_respond", "slow_time_to_resolution"],
  minimum_operating_output_too_low: ["throughput_not_sustained_over_time"],
};

// ─── Keyword → subdomain mapping ────────────────────────────────────────────
// For each subdomain, keywords that should appear in KPI text fields.
// More specific keywords = better matches. Checked against: measures + definition + indicates + kpi_name

const KEYWORD_MAP = {
  // Output and Throughput
  not_hitting_production_targets: ["production target", "target output", "output target", "production attainment"],
  output_below_target: ["output below", "below target", "output gap", "net output", "net production", "total output", "gross output"],
  insufficient_good_output: ["good output", "usable output", "conforming output", "good_output", "first.pass", "yield"],
  capacity_not_fully_utilized: ["capacity utiliz", "utiliz.*rate", "idle.*time", "asset utiliz", "theoretical capacity"],
  constraint_limiting_output: ["constraint.*output", "bottleneck.*throughput", "constraint throughput", "constraint.*contribut"],
  throughput_change_between_periods: ["rate of change", "throughput.*change", "period.*comparison"],
  throughput_not_sustained_over_time: ["sustained throughput", "steady.state", "sustained.*over time", "minimum.*throughput"],
  peak_output_not_achieved: ["peak throughput", "maximum throughput", "peak.*output", "peak.*achieved"],

  // Flow Balance and Inventory
  wip_exceeds_target: ["wip", "work.in.process", "work.in.progress", "wip_level", "wip_turnover"],
  process_starvation_occurring: ["starvation", "starv"],
  process_blockage_occurring: ["blockage", "blocked"],
  poor_flow_efficiency: ["flow efficien", "flow_efficien", "value.added.*time"],
  line_imbalance_present: ["line balance", "balance index", "imbalance"],
  inventory_exceeds_demand: ["inventory.*day", "inventory.*demand", "days on hand", "inventory_turnover", "inventory turnover"],
  poor_inventory_accuracy: ["inventory accura"],
  material_delay_between_steps: ["material delay", "inter.process wait", "queue time", "wait time between", "transfer"],

  // Availability and Downtime
  too_much_downtime: ["downtime(?!.*root)(?!.*cause)(?!.*frequen)(?!.*planned)(?!.*unplanned)(?!.*idle)(?!.*run time)(?!.*startup)", "total.*downtime", "elapsed time.*unavailable"],
  excessive_unplanned_downtime: ["unplanned downtime", "unplanned_downtime"],
  frequent_stops: ["downtime frequen", "stop frequen", "failure frequen", "failure_frequency", "downtime_frequency"],
  long_downtime_duration: ["downtime duration", "average downtime", "average_downtime", "mean.*time.*repair", "mttr"],
  excessive_startup_time: ["startup time", "start.up time"],
  excessive_idle_time: ["idle time", "idle_time", "idle.*energy"],
  low_run_time_ratio: ["run time ratio", "run_time_ratio", "uptime"],
  equipment_not_available_when_needed: ["availability(?!.*run)", "asset.*available", "equipment.*available", "time.*available"],
  downtime_root_causes_unknown: ["time.in.state", "time_in_state", "downtime.*categor", "downtime.*classif"],

  // Maintenance and Asset Health
  equipment_is_unreliable: ["mean time between failure", "mtbf", "failure rate", "failure_rate", "unreliab"],
  long_repair_times: ["time to repair", "repair time", "mttr", "mean.*time.*restor"],
  maintenance_is_reactive: ["planned vs unplanned", "reactive.*maintenance", "planned_vs_unplanned", "preventive.*vs.*corrective"],
  preventive_maintenance_not_completed: ["preventive maintenance", "preventive_maintenance", "pm completion"],
  high_maintenance_cost: ["maintenance cost(?!.*linked)", "maintenance_cost(?!.*per_output)"],
  maintenance_cost_not_linked_to_output: ["maintenance cost per output", "maintenance_cost_per_output", "maintenance cost per asset", "maintenance_cost_per_asset"],
  repeat_failures_occur: ["repeat failure", "repeat_failure"],
  maintenance_backlog_is_high: ["backlog.*size", "backlog_size", "work.order.*complet"],
  lack_of_asset_condition_visibility: ["asset health", "asset_health", "condition.*deviat", "condition_deviat", "remaining useful life", "remaining_useful_life"],
  spare_parts_not_available: ["spare part"],

  // Performance and Speed Loss
  actual_rate_below_expected: ["actual.*rate", "performance.*rate", "rate_efficiency", "rate efficien", "actual vs theoretical"],
  cycle_time_longer_than_expected: ["cycle time(?!.*loss)", "actual_cycle_time", "actual cycle time", "ideal_cycle_time", "ideal cycle time"],
  excessive_speed_loss: ["speed loss", "speed_loss", "cycle time loss", "cycle_time_loss"],
  frequent_microstops: ["microstop", "micro.stop"],
  gap_between_actual_and_theoretical_output: ["actual vs theoretical", "actual_vs_theoretical", "theoretical.*capacity", "theoretical_capacity"],
  poor_rate_efficiency: ["rate efficien", "rate_efficien", "performance rate", "performance_rate"],
  high_speed_variability: ["speed variab", "speed_variab", "rate.*variab", "speed.*variab"],
  bottleneck_limits_system_speed: ["bottleneck", "constraint.*speed", "system.*throughput.*sensitiv", "bottleneck_identif", "bottleneck identif"],

  // Quality and Conformance
  defect_rates_too_high: ["defect rate", "defect_rate"],
  scrap_levels_too_high: ["scrap rate", "scrap_rate", "material loss", "material_loss"],
  rework_is_excessive: ["rework rate", "rework_rate", "rework time", "rework_time", "rework cost", "rework_cost"],
  low_first_pass_yield: ["first pass yield", "first_pass_yield", "first.pass yield"],
  high_cost_of_poor_quality: ["cost of poor quality", "cost_of_poor_quality", "quality loss", "quality_loss"],
  frequent_process_deviations: ["deviation", "process capability", "process_capability", "out of spec", "out_of_spec", "process drift"],
  high_customer_reject_rate: ["customer reject", "customer_reject"],
  high_scrap_cost: ["scrap cost", "scrap_cost(?!.*financial)"],
  inconsistent_product_quality: ["batch acceptance", "batch_acceptance", "overall yield", "overall_yield", "defects per unit", "defects_per_unit", "inconsistent.*quality"],

  // Resource Efficiency and Utilities
  excessive_energy_consumption: ["energy consum", "energy_consum"],
  high_energy_per_unit: ["energy per unit", "energy_per_unit"],
  high_material_loss: ["material loss", "material_loss", "material efficien", "material_efficien"],
  excessive_waste_generation: ["waste generat", "waste_generat", "byproduct"],
  poor_conversion_efficiency: ["conversion efficien", "conversion_efficien", "conversion_cost", "conversion cost"],
  excessive_water_usage: ["water usage", "water_usage"],
  high_resource_cost_per_unit: ["resource cost", "resource_cost", "resource intensit", "resource_intensit"],
  high_idle_energy_consumption: ["idle energy", "idle_energy", "idle.*consum"],
  utility_cost_unknown: ["utility.*consum", "utility_consum", "utility.*loss", "utility_loss", "utility.*rate", "utility_rate"],

  // Labor and Work Execution
  labor_hours_per_unit_too_high: ["labor hours per unit", "labor_hours_per_unit"],
  low_labor_utilization: ["labor utiliz", "labor_utiliz"],
  excessive_overtime: ["overtime", "over_time"],
  high_labor_cost_per_unit: ["labor cost per unit", "labor_cost_per_unit"],
  low_work_completion_rate: ["work.*completion", "work_completion", "work.*order.*complet", "work_order_complet"],
  poor_schedule_adherence_by_labor: ["schedule adherence.*labor", "schedule_adherence_labor"],
  low_labor_productivity: ["labor product", "labor_product", "labor efficien", "labor_efficien", "value.added labor", "value_added_labor"],
  high_crew_performance_variability: ["crew.*variab", "crew_performance", "crew performance"],

  // Planning and Schedule Attainment
  poor_schedule_adherence: ["schedule adherence(?!.*labor)", "schedule_adherence(?!.*labor)", "schedule attain", "schedule_attain", "production attain", "production_attain"],
  poor_on_time_delivery: ["on.time delivery", "on_time_delivery"],
  inaccurate_forecasts: ["forecast accura", "forecast_accura", "forecast error", "forecast_error", "planning accura", "planning_accura"],
  excessive_changeover_time: ["changeover time", "changeover_time"],
  high_schedule_volatility: ["schedule volatil", "schedule_volatil", "production plan stability", "production_plan_stability", "expedit"],
  long_order_lead_time: ["order lead time", "order_lead_time"],
  low_order_completion_rate: ["order completion", "order_completion"],
  poor_planning_accuracy: ["planning accura", "planning_accura"],

  // Cost and Profitability
  cost_per_unit_too_high: ["cost per unit", "cost_per_unit"],
  high_conversion_cost: ["conversion cost", "conversion_cost"],
  high_energy_cost_per_unit: ["energy cost", "energy_cost"],
  high_labor_cost_ratio: ["labor cost ratio", "labor_cost_ratio", "direct vs indirect", "direct_vs_indirect"],
  excessive_waste_cost: ["waste cost", "waste_cost", "scrap cost financial", "scrap_cost_financial"],
  high_cost_variance: ["cost variance", "cost_variance"],
  low_margin_per_unit: ["margin per unit", "margin_per_unit", "contribution margin", "contribution_margin"],
  low_operating_margin: ["operating margin", "operating_margin", "total operating cost", "total_operating_cost"],

  // Safety, Risk, and Compliance
  high_incident_rate: ["incident rate", "incident_rate", "recordable injury", "recordable_injury"],
  high_near_miss_rate: ["near miss", "near_miss"],
  excessive_alarm_rate: ["alarm rate", "alarm_rate", "alarm.*rate"],
  slow_alarm_response: ["alarm response", "alarm_response", "alarm.*response"],
  low_compliance_rate: ["compliance rate", "compliance_rate", "training compliance", "training_compliance", "permit compliance", "permit_compliance"],
  unsafe_conditions_persist: ["unsafe condition", "unsafe_condition", "safety intervention", "safety_intervention"],
  excessive_exposure_time: ["exposure time", "exposure_time"],
  environmental_exceedances: ["environmental exceedance", "environmental_exceedance"],

  // Stability and Decision Confidence
  high_variability_in_process: ["coefficient of variation", "coefficient_of_variation", "standard deviation", "standard_deviation", "kpi variab", "kpi_variab", "flow variab", "flow_variab"],
  poor_process_capability: ["process capability", "process_capability", "process_capability_index"],
  inconsistent_kpis: ["signal.*noise", "signal_to_noise", "kpi.*variab", "kpi_variab"],
  low_data_availability: ["data availab", "data_availab"],
  high_data_latency: ["data latency", "data_latency"],
  process_drift_present: ["process drift", "process_drift", "rate of change", "rate_of_change", "deviation frequency", "deviation_frequency"],
  high_variance_to_target: ["variance to target", "variance_to_target"],
  low_predictability: ["predictab", "predictability_index"],

  // Constraint and System Dynamics
  constraint_not_identified: ["bottleneck identif", "bottleneck_identif"],
  low_constraint_utilization: ["constraint utiliz", "constraint_utiliz"],
  lost_throughput_due_to_constraint: ["lost throughput.*constraint", "lost_throughput", "constraint throughput contrib", "constraint_throughput_contrib"],
  high_constraint_downtime_impact: ["constraint downtime", "constraint_downtime", "constraint.*downtime"],
  high_constraint_speed_loss: ["constraint speed", "constraint_speed", "constraint.*speed"],
  system_sensitive_to_constraint_changes: ["system throughput sensitiv", "system_throughput_sensitiv", "system.*sensitiv"],

  // Coordination and Dependency Losses
  handoff_delays_between_processes: ["handoff delay", "handoff_delay"],
  synchronization_loss_between_steps: ["synchronization loss", "synchronization_loss"],
  excessive_inter_process_wait_time: ["inter.process wait", "inter_process_wait"],
  high_dependency_delay_rate: ["dependency delay", "dependency_delay"],
  low_transfer_efficiency: ["transfer efficien", "transfer_efficien"],

  // Degradation and Predictive Indicators
  performance_degrading_over_time: ["performance degradat", "performance_degradat"],
  low_asset_health_index: ["asset health", "asset_health"],
  remaining_useful_life_shortening: ["remaining useful life", "remaining_useful_life"],
  condition_deviation_detected: ["condition deviat", "condition_deviat"],
  low_failure_prediction_confidence: ["failure predict", "failure_predict"],

  // Decision and Response Effectiveness
  slow_time_to_detect: ["time to detect", "time_to_detect"],
  slow_time_to_respond: ["time to respond", "time_to_respond", "action completion", "action_completion"],
  slow_time_to_resolution: ["time to resol", "time_to_resol"],
  low_alert_effectiveness: ["alert effective", "alert_effective", "alert.*effective"],
  long_action_completion_time: ["action completion", "action_completion", "action.*completion"],
  high_decision_latency: ["decision latency", "decision_latency", "decision.*latency"],
};

// ─── Matching engine ────────────────────────────────────────────────────────

function buildSearchText(kpi) {
  return [kpi.kpi_id, kpi.kpi_name, kpi.measures, kpi.definition, kpi.indicates]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
}

function matchSubdomains(kpi) {
  const text = buildSearchText(kpi);
  const domainIds = kpi.problem_domains_associated || [];

  // Step 1: Apply direct mappings for any orphaned old subdomain IDs
  let seedSubs = [];
  for (const oldSub of kpi.problem_subdomains_associated || []) {
    if (DIRECT_MAP[oldSub]) {
      seedSubs.push(...DIRECT_MAP[oldSub]);
    } else {
      // Keep if it's still valid
      const validSubs = new Set(catalog.problem_subdomains.map((s) => s.id));
      if (validSubs.has(oldSub)) seedSubs.push(oldSub);
    }
  }

  // Step 2: Keyword matching — only within the KPI's associated domains
  const candidates = new Map(); // subdomain_id → score
  for (const domainId of domainIds) {
    const domainSubs = subsByDomain[domainId] || [];
    for (const subId of domainSubs) {
      const patterns = KEYWORD_MAP[subId] || [];
      for (const pattern of patterns) {
        try {
          const regex = new RegExp(pattern, "i");
          if (regex.test(text)) {
            candidates.set(subId, (candidates.get(subId) || 0) + 1);
          }
        } catch {
          // Simple string match fallback
          if (text.includes(pattern.toLowerCase())) {
            candidates.set(subId, (candidates.get(subId) || 0) + 1);
          }
        }
      }
    }
  }

  // Step 3: Merge seed + keyword matches, deduplicate, take top matches
  const allMatches = new Set(seedSubs);
  const sorted = [...candidates.entries()].sort((a, b) => b[1] - a[1]);
  for (const [subId] of sorted) {
    allMatches.add(subId);
  }

  // Limit to max 4 subdomains, ensuring at least one per associated domain if possible
  const result = [];
  const coveredDomains = new Set();
  const subDomainLookup = {};
  for (const sub of catalog.problem_subdomains) {
    subDomainLookup[sub.id] = sub.domain_id;
  }

  // First pass: add matches, tracking which domains are covered
  for (const subId of allMatches) {
    if (result.length >= 4) break;
    const dom = subDomainLookup[subId];
    if (dom) {
      result.push(subId);
      coveredDomains.add(dom);
    }
  }

  // Second pass: ensure each associated domain has at least one subdomain
  for (const domainId of domainIds) {
    if (coveredDomains.has(domainId)) continue;
    if (result.length >= 4) break;
    // Pick the best keyword match for this domain, or first subdomain
    const domainSubs = subsByDomain[domainId] || [];
    const best = domainSubs.find((s) => candidates.has(s)) || domainSubs[0];
    if (best) {
      result.push(best);
      coveredDomains.add(domainId);
    }
  }

  return result;
}

// ─── Process all KPI files ──────────────────────────────────────────────────

const files = fs
  .readdirSync(kpiDir)
  .filter((f) => f.endsWith(".json") && f !== "kpi-list.json");

let updated = 0;
let unchanged = 0;
const noMatch = [];

for (const file of files) {
  const filePath = path.join(kpiDir, file);
  try {
    const kpi = JSON.parse(fs.readFileSync(filePath, "utf-8"));
    const oldSubs = kpi.problem_subdomains_associated || [];
    const newSubs = matchSubdomains(kpi);

    if (newSubs.length === 0) {
      noMatch.push(kpi.kpi_id);
    }

    const changed =
      newSubs.length !== oldSubs.length ||
      newSubs.some((s, i) => s !== oldSubs[i]);

    if (changed) {
      kpi.problem_subdomains_associated = newSubs;
      fs.writeFileSync(filePath, JSON.stringify(kpi, null, 2) + "\n");
      updated++;
    } else {
      unchanged++;
    }
  } catch (err) {
    console.error(`Error processing ${file}: ${err.message}`);
  }
}

// ─── Report ─────────────────────────────────────────────────────────────────

console.log(`\nRemapping complete:`);
console.log(`  Updated: ${updated}`);
console.log(`  Unchanged: ${unchanged}`);
console.log(`  No subdomain match: ${noMatch.length}`);
if (noMatch.length > 0) {
  console.log(`  Unmatched KPIs: ${noMatch.join(", ")}`);
}

// Coverage report
const validSubs = new Set(catalog.problem_subdomains.map((s) => s.id));
const usedSubs = new Set();
for (const file of files) {
  try {
    const kpi = JSON.parse(
      fs.readFileSync(path.join(kpiDir, file), "utf-8")
    );
    for (const s of kpi.problem_subdomains_associated || []) usedSubs.add(s);
  } catch {}
}
const stillUnmapped = [...validSubs].filter((s) => !usedSubs.has(s));
console.log(`\nSubdomain coverage:`);
console.log(`  Total subdomains: ${validSubs.size}`);
console.log(`  Mapped by KPIs: ${usedSubs.size}`);
console.log(`  Still unmapped: ${stillUnmapped.length}`);
if (stillUnmapped.length > 0) {
  console.log(`  Unmapped: ${stillUnmapped.join(", ")}`);
}
