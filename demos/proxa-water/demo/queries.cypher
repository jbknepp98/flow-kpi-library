// Proxa ZLD demo: Atlas queries, one block per domain.
// Paste any block into Ask Gage (Atlas top bar) with that domain open, or POST it to
//   /api/v1/branches/main/domains/<domain>/queries
// Bound properties are compounds: read .Value (and .Timestamp / .Quality when you want them).

// ============================================================================================
// Domain: proxa-process (Treatment Process, owned by process engineering)
// ============================================================================================

// P1. What is every RO train doing right now, and what recovery is it getting?
MATCH (ro:ReverseOsmosisTrain)
RETURN ro.Label AS Train,
       ro.ROTrainState.Value AS State,
       ro.FeedFlow.Value AS FeedM3h,
       ro.PermeateFlow.Value AS PermeateM3h,
       CASE WHEN ro.FeedFlow.Value > 1 THEN 100.0 * ro.PermeateFlow.Value / ro.FeedFlow.Value ELSE null END AS RecoveryPct,
       ro.DifferentialPressure.Value AS DPbar
ORDER BY Train

// P2. The zero liquid discharge path: everything downstream of the mine water dam.
MATCH (dam:FeedNode {Label: 'Mine Water Dam'})-[:feeds*1..6]->(n)
RETURN n.Label AS Reached, count(*) AS Paths
ORDER BY Reached

// P3. What has to be running for the crystallizer to make salt? (walk the feeds graph upstream)
MATCH (u)-[:feeds*1..5]->(cr:Crystallizer)
RETURN u.Label AS Upstream, count(*) AS Paths
ORDER BY Upstream

// P4. Where does product water come from right now?
MATCH (src)-[f:feeds]->(tank:FeedNode {Label: 'Product Water Tank'})
RETURN src.Label AS Source, f.Label AS Stream

// P5. Context behind one unit: the Historian tags Atlas bound to RO Train 2, with units from the Historian.
MATCH (ro:ReverseOsmosisTrain {Label: 'RO Train 2'})-[:equipmentContainsTag]->(t)
RETURN t.Label AS Tag, t.UOM AS Unit, t.Data.Value AS Value, t.Data.Timestamp AS At

// P6. History through the model, not the tag name: RO Train 1 differential pressure (default recent lookback).
MATCH (ro:ReverseOsmosisTrain {Label: 'RO Train 1'})
UNWIND ro.DifferentialPressure AS dp
RETURN dp.Timestamp AS Time, dp.Value AS DPbar
ORDER BY Time

// ============================================================================================
// Domain: proxa-assets (Asset Health, owned by maintenance)
// ============================================================================================

// A1. Rank the high pressure pumps by vibration, with load context so a reading means something.
MATCH (p:HighPressurePump)
RETURN p.Label AS Pump,
       p.ROTrainState.Value AS TrainState,
       p.Vibration.Value AS VibMmS,
       p.BearingTemperature.Value AS BearingC,
       p.MotorPower.Value AS kW
ORDER BY VibMmS DESC

// A2. CIP candidates: membrane racks over 3 bar DP, and the pump paying the energy penalty for it.
MATCH (p:HighPressurePump)-[:feeds]->(m:MembraneRack)
WHERE m.DifferentialPressure.Value > 3.0
RETURN m.Label AS Rack, m.DifferentialPressure.Value AS DPbar, m.PermeateFlow.Value AS PermeateM3h,
       p.Label AS Pump, p.MotorPower.Value AS kW

// A3. Specific energy of desalination (kWh per m3 of permeate), per train.
MATCH (p:HighPressurePump)-[:feeds]->(m:MembraneRack)
WHERE m.PermeateFlow.Value > 1
RETURN p.Label AS Pump, p.MotorPower.Value / m.PermeateFlow.Value AS kWhPerM3
ORDER BY kWhPerM3 DESC

// A4. Vapour compressors on the ZLD train.
MATCH (vc:VapourCompressor)
RETURN vc.Label AS Compressor, vc.Vibration.Value AS VibMmS, vc.MotorPower.Value AS kW

// ============================================================================================
// Domain: proxa-quality (Water Quality and Compliance, owned by environmental / QA)
// ============================================================================================

// Q1. Is the water we are returning for reuse in specification right now?
MATCH (pw:ProductWaterMonitor)
RETURN pw.ProductWaterState.Value AS Destination,
       pw.Conductivity.Value AS CondUsCm, pw.pH.Value AS pH, pw.Turbidity.Value AS NTU,
       pw.Flow.Value AS FlowM3h, pw.VolumeTotal.Value AS ReturnedM3

// Q2. What is coming in? (acid mine drainage signature: low pH, high sulfate)
MATCH (fw:FeedWaterMonitor)
RETURN fw.FeedWaterState.Value AS Condition, fw.pH.Value AS pH,
       fw.Conductivity.Value AS CondUsCm, fw.Sulfate.Value AS SulfateMgL, fw.Flow.Value AS FlowM3h

// Q3. Overall salt rejection, feed to product.
MATCH (fw:FeedWaterMonitor)
MATCH (pw:ProductWaterMonitor)
RETURN fw.Conductivity.Value AS FeedUsCm, pw.Conductivity.Value AS ProductUsCm,
       100.0 - 100.0 * pw.Conductivity.Value / fw.Conductivity.Value AS SaltRejectionPct

// Q4. Early warning: which RO train's permeate is drifting? (a membrane or O-ring breach shows here first)
MATCH (ps:PermeateSamplePoint)
RETURN ps.Label AS SamplePoint, ps.Conductivity.Value AS CondUsCm, ps.Flow.Value AS FlowM3h
ORDER BY CondUsCm DESC

// Q5. Product water conductivity history (default recent lookback), the record a regulator asks for.
MATCH (pw:ProductWaterMonitor)
UNWIND pw.Conductivity AS c
RETURN c.Timestamp AS Time, c.Value AS CondUsCm
ORDER BY Time
