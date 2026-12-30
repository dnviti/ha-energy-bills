/*
 * Solar planner card of Energy Bills: what more panels, a battery, a heat pump or an
 * electric car would change. No dependencies. The first half is the simulation, free of
 * any browser API so that the tests can run it in node; the second half is the card.
 */

const CARD_TAG = "energy-bills-pv-planner-card";
const EDITOR_TAG = "energy-bills-pv-planner-card-editor";
const DOMAIN = "energy_bills";

/* ==== Simulation: 8760 hours of a local calendar year ==== */

const DAYS = 365;
const HOURS = DAYS * 24;
const MONTH_DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
const MONTH_OF_DAY = MONTH_DAYS.flatMap((days, month) => Array(days).fill(month));
/* Loss of planned panels: cables, inverter, dirt. The usual PVGIS value. */
const NEW_ARRAY_LOSS = 14;
const NEW_BATTERY_EFFICIENCY = 90;
/* Without a chosen power, a new battery fills or empties in two hours. */
const NEW_BATTERY_HOURS = 2;
/* Outdoor temperatures where heating and cooling start, and the least span to full power. */
const HEATING_BASE = 16;
const COOLING_BASE = 23;
const MIN_SPAN = 6;
/* A sunny day after many dull ones: how far above its month a day may go. */
const MAX_WEATHER = 3;
const MIN_DAYS_PER_MONTH = 7;

const normalize = (values) => { const total = values.reduce((a, b) => a + b, 0); return values.map((v) => v / total); };
const HOUSE_SHAPE = normalize([0.65, 0.6, 0.55, 0.52, 0.52, 0.55, 0.75, 0.85, 0.95, 1.05, 1.1, 1.15, 1.3, 1.2, 1.1, 1.1, 1.1, 1.15, 1.25, 1.35, 1.25, 1.1, 0.95, 0.8]);
const CAR_NIGHT_SHAPE = normalize([1, 1, 1, 1, 1, 0.5, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.5]);
const CAR_DAY_SHAPE = normalize([0, 0, 0, 0, 0, 0, 0, 0, 0, 0.8, 1.2, 1.5, 1.5, 1.4, 1.1, 0.5, 0, 0, 0, 0, 0, 0, 0, 0]);

const sum = (values) => values.reduce((a, b) => a + b, 0);
const clamp = (value, low, high) => Math.min(high, Math.max(low, value));
const quantile = (values, q) => { const sorted = [...values].sort((a, b) => a - b); return sorted[Math.floor((sorted.length - 1) * q)]; };
export const planeKey = (tilt, azimuth) => `${tilt}/${((azimuth % 360) + 360) % 360}`;

/* Unpack one plane: hourly kWh of 1 kWp, and its mean day in each month. */
function unpackPlane(plane) {
  const hourly = Float64Array.from(plane.hourly, (v) => v / 1000);
  const meanDay = MONTH_DAYS.map(() => new Float64Array(24));
  for (let h = 0; h < HOURS; h++) { const m = MONTH_OF_DAY[(h / 24) | 0]; meanDay[m][h % 24] += hourly[h] / MONTH_DAYS[m]; }
  return { hourly, meanDay, monthly: meanDay.map((day, m) => sum(day) * MONTH_DAYS[m]) };
}

/* Prepare everything that does not depend on the plan. */
export function buildModel(data) {
  const { usage, arrays, batteries, settings, loads } = data;
  const load = Float64Array.from(usage.load);
  const car = usage.ev ? Float64Array.from(usage.ev) : new Float64Array(HOURS);
  const house = load.map((v, h) => Math.max(0, v - car[h]));
  const planes = new Map(Object.entries(data.planes).map(([key, plane]) => [key, unpackPlane(plane)]));

  /* 0 at the base temperature, 1 on the coldest or warmest hours of the year. */
  const t = data.temperature;
  const coldest = quantile(t, 0.01), warmest = quantile(t, 0.99);
  const heatNeed = Float64Array.from(t, (v) => clamp((HEATING_BASE - v) / Math.max(MIN_SPAN, HEATING_BASE - coldest), 0, 1));
  const coolNeed = Float64Array.from(t, (v) => clamp((v - COOLING_BASE) / Math.max(MIN_SPAN, warmest - COOLING_BASE), 0, 1));

  /* Measured production tells which days were sunny: planned panels follow the same weather. */
  const weather = Array(DAYS).fill(null);
  let measured = null, measuredMeanDay = null;
  if (usage.solar) {
    measured = usage.solar;
    measuredMeanDay = MONTH_DAYS.map(() => new Float64Array(24));
    const days = Array(12).fill(0), daySum = Array(DAYS).fill(null);
    for (let d = 0; d < DAYS; d++) {
      const hours = measured.slice(d * 24, d * 24 + 24);
      if (hours.every((v) => v === null)) continue;
      daySum[d] = sum(hours);
      days[MONTH_OF_DAY[d]] += 1;
      hours.forEach((v, h) => { measuredMeanDay[MONTH_OF_DAY[d]][h] += v || 0; });
    }
    measuredMeanDay.forEach((day, m) => day.forEach((v, h) => { day[h] = days[m] ? v / days[m] : 0; }));
    for (let d = 0; d < DAYS; d++) {
      const m = MONTH_OF_DAY[d], mean = sum(measuredMeanDay[m]);
      if (daySum[d] !== null && days[m] >= MIN_DAYS_PER_MONTH && mean > 0) weather[d] = Math.min(MAX_WEATHER, daySum[d] / mean);
    }
  }
  return {
    load, car, house, heatNeed, coolNeed, weather, measured, measuredMeanDay, planes, arrays, batteries, loads, settings,
    hasCar: !!usage.ev,
    reference: planeKey(data.reference.tilt, data.reference.azimuth),
    fullLoadHours: { heating: sum(heatNeed), cooling: sum(coolNeed) },
  };
}

export const addPlane = (model, key, plane) => { model.planes.set(key, unpackPlane(plane)); };
const planeOf = (model, array) => model.planes.get(planeKey(array.tilt, array.azimuth)) || model.planes.get(model.reference);

/* A plan with no additions. `money` holds only prices and costs changed in the card. */
export const emptyPlan = (money = {}) => ({
  removed: [], arrays: [], batteryKwh: 0, batteryKw: 0, inverterKw: null,
  rooms: [], heatingKw: 0, coolingKw: 0, heatingUse: 100, coolingUse: 100, scop: 3.5, seer: 5,
  carKm: 0, carSun: 50, carMove: false, extraKwhDay: 0, money: { ...money },
});

/* A saved plan may be old or damaged: keep only values that make sense. */
export function cleanPlan(raw) {
  const plan = emptyPlan();
  if (!raw || typeof raw !== "object") return plan;
  const number = (v, low, high) => typeof v === "number" && Number.isFinite(v) && v >= low && v <= high;
  const limits = { batteryKwh: [0, 1000], batteryKw: [0, 1000], heatingKw: [0, 500], coolingKw: [0, 500], heatingUse: [0, 100], coolingUse: [0, 200], scop: [1, 10], seer: [1, 15], carKm: [0, 500000], carSun: [0, 100], extraKwhDay: [-100, 1000] };
  for (const [key, [low, high]] of Object.entries(limits)) if (number(raw[key], low, high)) plan[key] = raw[key];
  if (number(raw.inverterKw, 0, 1000)) plan.inverterKw = raw.inverterKw;
  plan.carMove = raw.carMove === true;
  for (const key of ["removed", "rooms"]) if (Array.isArray(raw[key])) plan[key] = raw[key].filter((id) => typeof id === "string");
  if (Array.isArray(raw.arrays)) {
    plan.arrays = raw.arrays
      .filter((a) => a && number(a.kwp, 0, 1000) && number(a.tilt, 0, 90) && number(a.azimuth, 0, 360))
      .map(({ kwp, tilt, azimuth }) => ({ kwp, tilt: Math.round(tilt), azimuth: Math.round(azimuth) }));
  }
  if (raw.money && typeof raw.money === "object") for (const [key, value] of Object.entries(raw.money)) if (number(value, 0, 1e12)) plan.money[key] = value;
  return plan;
}

/* Hourly production of existing and planned panels, in kWh. */
function production(model, plan) {
  const kept = model.arrays.filter((a) => !plan.removed.includes(a.id));
  const scaled = (list) => list.map((a) => ({ plane: planeOf(model, a), kwp: a.kwp * (1 - (a.loss ?? NEW_ARRAY_LOSS) / 100) }));
  const old = scaled(kept), all = scaled(model.arrays), added = scaled(plan.arrays);
  /* Measured panels count for the part that stays on the roof. */
  const share = MONTH_DAYS.map((_, m) => {
    if (kept.length === model.arrays.length) return 1;
    const expected = (list) => sum(list.map((a) => a.kwp * a.plane.monthly[m]));
    return expected(all) > 0 ? expected(old) / expected(all) : 0;
  });
  const existing = new Float64Array(HOURS), planned = new Float64Array(HOURS);
  for (let d = 0; d < DAYS; d++) {
    const m = MONTH_OF_DAY[d], start = d * 24, w = model.weather[d];
    const isMeasured = model.measured !== null && model.measured.slice(start, start + 24).some((v) => v !== null);
    for (let h = 0; h < 24; h++) {
      const i = start + h;
      if (isMeasured) existing[i] = (model.measured[i] || 0) * share[m];
      else if (model.arrays.length) for (const a of old) existing[i] += a.kwp * a.plane.hourly[i];
      else if (model.measured) existing[i] = model.measuredMeanDay[m][h];
      for (const a of added) planned[i] += a.kwp * (w === null ? a.plane.hourly[i] : a.plane.meanDay[m][h] * w);
    }
  }
  return { existing, planned };
}

/* Heat pump use: electricity per hour and fuel no longer burnt. */
function climate(model, plan) {
  const s = model.settings;
  const rooms = model.loads.filter((r) => plan.rooms.includes(r.id));
  const heatingKw = sum(rooms.map((r) => r.heating_kw)) + plan.heatingKw;
  const coolingKw = sum(rooms.map((r) => r.cooling_kw)) + plan.coolingKw;
  const heatWanted = heatingKw * model.fullLoadHours.heating * (plan.heatingUse / 100);
  /* With a known fuel consumption the house needs no more heat than it burns today. */
  const heatNeeded = s.fuel_yearly * (s.fuel_heating_share / 100) * s.fuel_kwh_per_unit;
  const heat = heatNeeded > 0 ? Math.min(heatWanted, heatNeeded) : heatWanted;
  const otherKw = Math.max(plan.heatingKw, plan.coolingKw), pumpPrice = plan.money.cost_per_heat_pump_kw ?? s.cost_per_heat_pump_kw;
  return {
    heating: heat > 0 ? heat / model.fullLoadHours.heating / plan.scop : 0,
    cooling: (coolingKw * (plan.coolingUse / 100)) / plan.seer,
    heatKwh: heat,
    fuelSaved: heatNeeded > 0 ? heat / s.fuel_kwh_per_unit : 0,
    cost: sum(rooms.map((r) => r.cost ?? 0)) + otherKw * pumpPrice,
    unpriced: otherKw > 0 && !pumpPrice,
    roomUnpriced: rooms.some((r) => typeof r.cost !== "number"),
  };
}

/* All batteries together, seen as one. */
function battery(model, plan) {
  const list = model.batteries.map((b) => ({ kwh: b.capacity, kw: b.power, efficiency: b.efficiency }));
  if (plan.batteryKwh > 0) list.push({ kwh: plan.batteryKwh, kw: plan.batteryKw || plan.batteryKwh / NEW_BATTERY_HOURS, efficiency: NEW_BATTERY_EFFICIENCY });
  const kwh = sum(list.map((b) => b.kwh));
  const roundTrip = kwh > 0 ? sum(list.map((b) => b.kwh * b.efficiency)) / kwh / 100 : 1;
  return { kwh, kw: sum(list.map((b) => b.kw)), eta: Math.sqrt(roundTrip) };
}

const FLOWS = ["existing", "planned", "production", "load", "direct", "charge", "discharge", "gridImport", "gridExport", "lost", "house", "car", "climate"];
const flows = () => Object.fromEntries(FLOWS.map((key) => [key, 0]));
const percent = (part, whole) => (whole > 0 ? clamp((part / whole) * 100, 0, 100) : 0);

export function simulate(model, plan) {
  const s = { ...model.settings, ...plan.money };
  const inverter = (plan.inverterKw ?? s.inverter_kw) || Infinity;
  const exportLimit = s.export_limit_kw || Infinity;
  const { existing, planned } = production(model, plan);
  const heatPump = climate(model, plan);
  const store = battery(model, plan);
  const newCarDay = ((plan.carKm / 100) * s.ev_kwh_per_100km) / DAYS;
  const carShape = CAR_DAY_SHAPE.map((v, h) => (plan.carSun / 100) * v + (1 - plan.carSun / 100) * CAR_NIGHT_SHAPE[h]);

  /* Dullest and sunniest quarter of the days of each month, for the typical day chart. */
  const dayTotal = Array.from({ length: DAYS }, (_, d) => { let v = 0; for (let i = d * 24; i < d * 24 + 24; i++) v += existing[i] + planned[i]; return v; });
  if (!sum(dayTotal)) { const ref = model.planes.get(model.reference).hourly; for (let i = 0; i < HOURS; i++) dayTotal[(i / 24) | 0] += ref[i]; }
  const kinds = MONTH_DAYS.map((_, m) => {
    const values = dayTotal.filter((_v, d) => MONTH_OF_DAY[d] === m);
    return { low: quantile(values, 0.25), high: quantile(values, 0.75) };
  });
  const profile = () => ({ days: 0, production: Array(24).fill(0), load: Array(24).fill(0), gridImport: Array(24).fill(0), level: Array(24).fill(0) });
  const months = MONTH_DAYS.map(() => ({ ...flows(), profiles: { average: profile(), cloudy: profile(), sunny: profile() } }));

  let level = store.kwh / 2, startLevel = 0, lowest = Infinity, highest = 0, worstDay = { day: 0, gridImport: -1 };
  const runDay = (d, record) => {
    const month = months[MONTH_OF_DAY[d]], kind = kinds[MONTH_OF_DAY[d]];
    let dayImport = 0, measuredCar = 0;
    if (plan.carMove) for (let i = d * 24; i < d * 24 + 24; i++) measuredCar += model.car[i];
    const buckets = record ? [month.profiles.average, ...(dayTotal[d] <= kind.low ? [month.profiles.cloudy] : []), ...(dayTotal[d] >= kind.high ? [month.profiles.sunny] : [])] : [];
    for (const b of buckets) b.days += 1;
    for (let h = 0; h < 24; h++) {
      const i = d * 24 + h;
      const house = plan.extraKwhDay ? Math.max(0, model.house[i] + plan.extraKwhDay * HOUSE_SHAPE[h]) : model.house[i];
      const car = (plan.carMove ? measuredCar * carShape[h] : model.car[i]) + newCarDay * carShape[h];
      const climateLoad = heatPump.heating * model.heatNeed[i] + heatPump.cooling * model.coolNeed[i];
      const load = house + car + climateLoad;
      const made = existing[i] + planned[i];

      const direct = Math.min(made, load, inverter);
      const charge = Math.max(0, Math.min(made - direct, store.kw, (store.kwh - level) / store.eta));
      level = Math.min(store.kwh, level + charge * store.eta);
      const spare = inverter - direct;
      const gridExport = Math.min(made - direct - charge, spare, exportLimit);
      const discharge = Math.max(0, Math.min(load - direct, store.kw, spare, level * store.eta));
      level = Math.max(0, level - discharge / store.eta);
      if (!record) continue;

      const gridImport = load - direct - discharge;
      lowest = Math.min(lowest, level); highest = Math.max(highest, level);
      dayImport += gridImport;
      month.existing += existing[i]; month.planned += planned[i]; month.production += made; month.load += load;
      month.direct += direct; month.charge += charge; month.discharge += discharge;
      month.gridImport += gridImport; month.gridExport += gridExport; month.lost += made - direct - charge - gridExport;
      month.house += house; month.car += car; month.climate += climateLoad;
      for (const b of buckets) { b.production[h] += made; b.load[h] += load; b.gridImport[h] += gridImport; b.level[h] += store.kwh ? (level / store.kwh) * 100 : 0; }
    }
    if (record && dayImport > worstDay.gridImport) worstDay = { day: d, gridImport: dayImport };
  };
  /* December first, unrecorded, so that January starts with a realistic charge. */
  for (let d = DAYS - 31; d < DAYS; d++) runDay(d, false);
  startLevel = level;
  for (let d = 0; d < DAYS; d++) runDay(d, true);

  for (const month of months) {
    month.autonomy = percent(month.load - month.gridImport, month.load);
    for (const p of Object.values(month.profiles)) for (const key of ["production", "load", "gridImport", "level"]) p[key] = p[key].map((v) => v / (p.days || 1));
  }
  const annual = Object.fromEntries(FLOWS.map((key) => [key, sum(months.map((m) => m[key]))]));
  const fuel = Math.max(0, s.fuel_yearly - heatPump.fuelSaved);
  const costs = { electricity: annual.gridImport * s.electricity_price, export: annual.gridExport * s.export_price, fuel: fuel * s.fuel_price, carFuel: -(plan.carKm / 100) * s.car_fuel_per_100km };
  return {
    annual, months, worstDay, costs, fuel,
    fuelSaved: heatPump.fuelSaved, heatKwh: heatPump.heatKwh,
    autonomy: percent(annual.load - annual.gridImport, annual.load),
    selfConsumption: percent(annual.direct + annual.charge, annual.production),
    yearlyCost: costs.electricity + costs.fuel + costs.carFuel - costs.export,
    battery: { ...store, startLevel, endLevel: level, lowest, highest },
    kwp: sum(model.arrays.filter((a) => !plan.removed.includes(a.id)).map((a) => a.kwp)) + sum(plan.arrays.map((a) => a.kwp)),
    addedKwp: sum(plan.arrays.map((a) => a.kwp)),
    climateCost: heatPump.cost, climateUnpriced: heatPump.unpriced, roomUnpriced: heatPump.roomUnpriced,
  };
}

/* Investment, tax credit paid over some years, and the year when it is earned back. */
export function finance(model, plan, base, sim) {
  const s = { ...model.settings, ...plan.money };
  const panels = sim.addedKwp * s.cost_per_kwp, storage = plan.batteryKwh * s.cost_per_battery_kwh;
  const works = sim.addedKwp > 0 || plan.batteryKwh > 0 ? s.fixed_cost : 0;
  const total = panels + storage + works + sim.climateCost;
  const credit = total * (s.tax_credit_percent / 100);
  const savings = base.yearlyCost - sim.yearlyCost;
  const rate = 1 + s.discount_rate / 100;
  let balance = -total, payback = total > 0 ? null : 0, value = -total;
  for (let year = 1; year <= 50; year++) {
    const flow = (savings + (year <= s.tax_credit_years ? credit / s.tax_credit_years : 0)) / rate ** year;
    if (payback === null && flow > 0 && balance + flow >= 0) payback = year - 1 - balance / flow;
    balance += flow;
    if (year <= s.horizon_years) value = balance;
  }
  /* Something is planned whose price nobody entered: the total would mislead. */
  const systemUnpriced = (sim.addedKwp > 0 && !s.cost_per_kwp) || (plan.batteryKwh > 0 && !s.cost_per_battery_kwh) || !!sim.climateUnpriced;
  const roomUnpriced = !!sim.roomUnpriced;
  return { unpriced: systemUnpriced || roomUnpriced, systemUnpriced, roomUnpriced, panels, storage, works, climate: sim.climateCost, total, credit, net: total - credit, savings, payback, value };
}

/* Examples sized on the consumption of the house. */
export function examples(model, reference) {
  const yearly = sum(model.load), s = model.settings;
  const kwp = clamp(Math.round(yearly / 1000), 2, 12), kwh = clamp(Math.round((yearly / DAYS) * 0.8), 3, 20);
  const panels = (size) => ({ arrays: [{ kwp: size, tilt: reference.tilt, azimuth: reference.azimuth }] });
  const heat = s.fuel_yearly * (s.fuel_heating_share / 100) * s.fuel_kwh_per_unit;
  const list = [{ id: "today", patch: {} }];
  if (model.hasCar) list.push({ id: "car", patch: { carMove: true, carSun: 80 } });
  list.push({ id: "panels", patch: panels(kwp) }, { id: "battery", patch: { ...panels(kwp), batteryKwh: kwh } });
  if (model.loads.length || heat > 0) {
    const pump = model.loads.length ? { rooms: model.loads.map((r) => r.id) } : { heatingKw: clamp(Math.round(heat / Math.max(500, model.fullLoadHours.heating)), 1, 30) };
    list.push({ id: "heating", patch: { ...panels(Math.round(kwp * 1.5)), batteryKwh: kwh, ...pump } });
  }
  list.push({ id: "large", patch: { ...panels(kwp * 2), batteryKwh: Math.round(kwh * 1.5) } });
  return list;
}

/* ==== Card ==== */

const TEXT = {
  en: {
    card_name: "Solar planner", card_description: "What more panels, a battery, a heat pump or an electric car would change on your bills.",
    title: "Extend your solar", loading: "Reading consumption and sunshine for your home…",
    failed: "The planner data could not be loaded.", retry: "Try again", no_entry: "Add the Energy Bills integration first: Settings, Devices & services.",
    examples: "Examples", tab_results: "Results", tab_panels: "Panels", tab_battery: "Battery and car", tab_climate: "Heating and cooling", tab_costs: "Costs", tab_compare: "Compare",
    ex_today: "As today", ex_today_help: "The system you already have.",
    ex_car: "Car on sunshine", ex_car_help: "No expense: you move charging to the sunny hours.",
    ex_panels: "Panels", ex_panels_help: "Panels facing the best direction.",
    ex_battery: "Panels and battery", ex_battery_help: "The battery covers most evenings.",
    ex_heating: "With heat pump", ex_heating_help: "You also heat and cool with electricity.",
    ex_large: "Large system", ex_large_help: "Twice the panels and a bigger battery.",
    ex_custom: "Yours", ex_custom_help: "The plan you changed here.",
    covered: "of consumption covered by sun and battery, today {today}", saved: "saved every year", more_cost: "more spent every year",
    invest: "to invest, after tax credit", invest_plain: "to invest", payback: "to earn it back", at_once: "At once", never: "Never", years: "{n} years",
    by_month: "Month by month", by_month_help: "Where the electricity you use comes from. Tap a month.",
    grid: "Grid", battery: "Battery", sun: "Sun", produced: "Produced by the panels", sun_battery: "Sun and battery",
    covered_month: "covered at {now}, today {today}", from_grid: "from the grid, today {today}", from_panels: "produced by the panels", to_grid: "sold to the grid",
    typical_day: "A typical day in {month}", kind_average: "Average", kind_cloudy: "Dull", kind_sunny: "Sunny", kind: "Weather",
    hour: "{h}:00", house_uses: "the house uses {v}", panels_make: "from the panels", battery_level: "battery charge, today {today}",
    year: "In a year", r_grid: "Bought from the grid", r_made: "Produced by the panels", r_sold: "Sold to the grid", r_lost: "Lost", r_lost_help: "The inverter or the export limit is too small.",
    r_use: "Consumption", r_use_help: "House, car, heating and cooling.", today_is: "Today {v}.",
    independence: "How independent you are", r_self: "Sunshine you use yourself", r_best: "Best month", r_worst: "Hardest month", r_worst_day: "Hardest day", from_the_grid: "{v} from the grid",
    r_fuel: "Fuel saved", r_fuel_help: "{v} still needed.",
    your_panels: "Panels you have", no_panels: "None yet. If you have panels, add them in the integration: Settings, Devices & services, Energy Bills.",
    keep: "Keep {name}", array_help: "{tilt}° tilt, facing {side}. About {v} a year.", production: "Production by month", have: "You have", planned: "Planned",
    new_panels: "New panels", add_panels: "Add panels", remove: "Remove", array_n: "Group {n}", power: "Power", tilt: "Tilt", tilt_help: "0° is flat, 90° is a wall.", facing: "Facing", yield: "{v} per kWp every year, after losses.",
    reading_plane: "Reading the sun for this direction…",
    battery_inverter: "Battery and inverter", battery_new: "Battery to add", battery_have: "You have {v} of usable capacity.", battery_none: "You have no battery.", battery_power: "Its power", auto_power: "{v}, automatic",
    inverter: "Inverter power", inverter_help: "All the panels and batteries together cannot deliver more than this.", no_limit: "no limit",
    car: "Electric car", car_km: "Kilometres a year with a new electric car", car_none: "none", car_km_v: "{v} km", car_use: "It would use {v} a year.", car_sun: "Charged in the sunny hours", car_sun_help: "Between 9 and 16, the rest at night.",
    car_move: "Also move the charging of the car I have", other_use: "Other consumption, more or less", as_now: "as now", per_day: "{v} a day",
    climate_rooms: "Rooms", climate_rooms_help: "Heat pump units you could install.", no_rooms: "You can list rooms or zones in the integration, each with its power and price.",
    room_help: "heating {heat}, cooling {cool}, {cost}", other_heating: "Other rooms, heating power", other_cooling: "Other rooms, cooling power",
    how_used: "How you use them", heating_use: "Use in winter", cooling_use: "Use in summer", scop: "Winter efficiency (SCOP)", scop_help: "Heat for each kWh of electricity.", seer: "Summer efficiency (SEER)",
    heat_made: "Heat produced", uses: "Uses {v} of electricity a year.",
    fuel_unknown: "To count the fuel you save, set your yearly heating fuel in the integration options.",
    investment: "Investment", no_expense: "This plan needs no expense.", c_panels: "Panels", c_battery: "Battery", c_climate: "Heat pumps", c_works: "Inverter and works", c_total: "Total",
    c_credit: "Tax credit", c_credit_help: "{v} a year for {n} years.", c_value: "Gain in {n} years", c_value_help: "Savings and tax credit, less the investment.", c_value_rate: "Future money counts less: {v} a year.",
    yearly: "Every year", y_electricity: "Electricity", y_fuel: "Heating fuel", y_sold: "Electricity sold", y_car: "Car fuel no longer bought", y_total: "In total", y_total_help: "Today {v}. Without fixed fees.",
    prices: "Energy prices", tariff: "Take prices from", tariff_current: "Current contract", tariff_average_12m: "Average of the last 12 months", tariff_custom: "My values",
    p_electricity: "Electricity, per kWh", p_export: "Electricity sold, per kWh", p_fuel: "Heating fuel, per {unit}", system_costs: "System prices",
    p_kwp: "Panels, per kWp", p_battery: "Battery, per kWh", p_heat_pump: "Heat pump, per kW", p_works: "Inverter and works, fixed", p_credit: "Tax credit, percent", p_rate: "Discount rate, percent",
    settings_link: "Change the starting values in the integration options",
    compare: "Plans compared", compare_help: "Same prices and same consumption. Tap a plan to use it.", plan_size: "{kwp} of panels, {kwh} of battery", cmp_covered: "covered", cmp_year: "a year", cmp_invest: "to invest", cmp_payback: "to earn it back",
    m_consumption_sensor: "No consumption sensor: set up the Energy dashboard or choose the grid sensor in the integration. The plan uses a typical house.",
    m_consumption_history: "Less than two weeks of consumption recorded: the plan uses a typical house for now.",
    m_arrays: "Home Assistant measures solar production, but the panels are not described: add them in the integration for better results.",
    m_batteries: "Home Assistant measures a battery that is not described: add it in the integration, or today's figures will be wrong.",
    m_costs: "Some prices are not set: enter energy and system prices under Costs.",
    m_room_cost: "A room in this plan has no price: enter it in the integration, or zero if it costs nothing.", room_no_cost: "price not set",
    sun_unavailable: "PVGIS, the solar database, does not answer now. These are rough estimates (about 25% either way); it will be asked again later.",
    sun_not_covered: "PVGIS does not cover your location. These are rough estimates: enter the monthly yields in the integration options.",
    sun_bad_answer: "PVGIS sent an answer that cannot be read. These are rough estimates; it will be asked again later.",
    foot_measured: "Calculated hour by hour on {n} days of measured consumption.", foot_typical: "Calculated hour by hour on a typical house of {v} a year.",
    foot_pvgis: "Sunshine: PVGIS {database}.", foot_manual: "Sunshine: monthly yields you entered.", foot_estimate: "Sunshine: estimate.",
    foot_prices: "Prices and costs are estimates: always ask for a quote.", reload: "Read the data again",
    no_unit: "unit", sides: ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"],
    editor_entry_id: "Energy Bills entry", editor_title: "Title", editor_tab: "First page shown",
  },
  it: {
    card_name: "Studio fotovoltaico", card_description: "Cosa cambierebbero in bolletta altri pannelli, una batteria, una pompa di calore o un'auto elettrica.",
    title: "Ampliare il fotovoltaico", loading: "Leggo i consumi e il sole della tua casa…",
    failed: "Non riesco a caricare i dati dello studio.", retry: "Riprova", no_entry: "Aggiungi prima l'integrazione Energy Bills: Impostazioni, Dispositivi e servizi.",
    examples: "Esempi", tab_results: "Risultati", tab_panels: "Pannelli", tab_battery: "Batteria e auto", tab_climate: "Caldo e fresco", tab_costs: "Costi", tab_compare: "Confronto",
    ex_today: "Come oggi", ex_today_help: "L'impianto che hai già.",
    ex_car: "Auto col sole", ex_car_help: "Nessuna spesa: sposti la ricarica nelle ore di sole.",
    ex_panels: "Pannelli", ex_panels_help: "Pannelli rivolti nella direzione migliore.",
    ex_battery: "Pannelli e batteria", ex_battery_help: "La batteria copre quasi tutte le sere.",
    ex_heating: "Con pompa di calore", ex_heating_help: "Scaldi e rinfreschi anche con la luce.",
    ex_large: "Impianto grande", ex_large_help: "Il doppio dei pannelli e una batteria più grande.",
    ex_custom: "Il tuo", ex_custom_help: "Quello che hai modificato qui.",
    covered: "dei consumi coperti da sole e batteria, oggi {today}", saved: "risparmiati ogni anno", more_cost: "di spesa in più ogni anno",
    invest: "da investire, tolte le detrazioni", invest_plain: "da investire", payback: "per rientrare della spesa", at_once: "Subito", never: "Mai", years: "{n} anni",
    by_month: "Mese per mese", by_month_help: "Da dove arriva la luce che usi. Tocca un mese.",
    grid: "Rete", battery: "Batteria", sun: "Sole", produced: "Prodotta dai pannelli", sun_battery: "Sole e batteria",
    covered_month: "coperto al {now}, oggi {today}", from_grid: "dalla rete, oggi {today}", from_panels: "prodotti dai pannelli", to_grid: "ceduti alla rete",
    typical_day: "Una giornata tipo, {month}", kind_average: "Media", kind_cloudy: "Nuvolosa", kind_sunny: "Di sole", kind: "Tempo",
    hour: "{h}:00", house_uses: "la casa usa {v}", panels_make: "dai pannelli", battery_level: "di carica della batteria, oggi {today}",
    year: "In un anno", r_grid: "Presi dalla rete", r_made: "Prodotti dai pannelli", r_sold: "Ceduti alla rete", r_lost: "Persi", r_lost_help: "L'inverter o il limite di cessione è troppo piccolo.",
    r_use: "Consumo", r_use_help: "Casa, auto, caldo e fresco.", today_is: "Oggi {v}.",
    independence: "Quanto sei autonomo", r_self: "Sole che usi tu", r_best: "Mese migliore", r_worst: "Mese più difficile", r_worst_day: "Giorno più difficile", from_the_grid: "{v} dalla rete",
    r_fuel: "Combustibile risparmiato", r_fuel_help: "Ne servono ancora {v}.",
    your_panels: "Pannelli che hai", no_panels: "Nessuno per ora. Se ne hai, aggiungili nell'integrazione: Impostazioni, Dispositivi e servizi, Energy Bills.",
    keep: "Tieni {name}", array_help: "Inclinati di {tilt}°, verso {side}. Circa {v} all'anno.", production: "Produzione mese per mese", have: "Che hai già", planned: "Nuovi",
    new_panels: "Pannelli nuovi", add_panels: "Aggiungi pannelli", remove: "Togli", array_n: "Gruppo {n}", power: "Potenza", tilt: "Inclinazione", tilt_help: "0° è in piano, 90° è una parete.", facing: "Verso", yield: "{v} per ogni kWp all'anno, tolte le perdite.",
    reading_plane: "Leggo il sole per questa direzione…",
    battery_inverter: "Batteria e inverter", battery_new: "Batteria da aggiungere", battery_have: "Ne hai già {v} utilizzabili.", battery_none: "Non hai una batteria.", battery_power: "La sua potenza", auto_power: "{v}, automatica",
    inverter: "Potenza dell'inverter", inverter_help: "Pannelli e batterie insieme non possono dare di più.", no_limit: "nessun limite",
    car: "Auto elettrica", car_km: "Chilometri all'anno con una nuova auto elettrica", car_none: "nessuno", car_km_v: "{v} km", car_use: "Userebbe {v} all'anno.", car_sun: "Ricarica nelle ore di sole", car_sun_help: "Tra le 9 e le 16, il resto di notte.",
    car_move: "Sposta anche la ricarica dell'auto che ho già", other_use: "Altri consumi, in più o in meno", as_now: "come ora", per_day: "{v} al giorno",
    climate_rooms: "Stanze", climate_rooms_help: "Le unità a pompa di calore che potresti installare.", no_rooms: "Nell'integrazione puoi elencare stanze o zone, ognuna con potenza e costo.",
    room_help: "caldo {heat}, fresco {cool}, {cost}", other_heating: "Altre stanze, potenza per scaldare", other_cooling: "Altre stanze, potenza per rinfrescare",
    how_used: "Come le usi", heating_use: "Uso d'inverno", cooling_use: "Uso d'estate", scop: "Efficienza d'inverno (SCOP)", scop_help: "Calore reso per ogni kWh di luce.", seer: "Efficienza d'estate (SEER)",
    heat_made: "Calore prodotto", uses: "Usa {v} di luce all'anno.",
    fuel_unknown: "Per contare il combustibile risparmiato, scrivi quanto ne usi in un anno nelle opzioni dell'integrazione.",
    investment: "Investimento", no_expense: "Questo piano non richiede spese.", c_panels: "Pannelli", c_battery: "Batteria", c_climate: "Pompe di calore", c_works: "Inverter e lavori", c_total: "Totale",
    c_credit: "Detrazione fiscale", c_credit_help: "{v} all'anno per {n} anni.", c_value: "Guadagno in {n} anni", c_value_help: "Risparmi e detrazione, meno l'investimento.", c_value_rate: "I soldi futuri valgono meno: {v} all'anno.",
    yearly: "Ogni anno", y_electricity: "Luce", y_fuel: "Combustibile per scaldare", y_sold: "Luce venduta", y_car: "Carburante non più comprato", y_total: "In tutto", y_total_help: "Oggi {v}. Senza quote fisse.",
    prices: "Prezzi dell'energia", tariff: "Prendi i prezzi da", tariff_current: "Contratto di oggi", tariff_average_12m: "Media degli ultimi 12 mesi", tariff_custom: "Valori miei",
    p_electricity: "Luce, per kWh", p_export: "Luce venduta, per kWh", p_fuel: "Combustibile, per {unit}", system_costs: "Prezzi dell'impianto",
    p_kwp: "Pannelli, per kWp", p_battery: "Batteria, per kWh", p_heat_pump: "Pompa di calore, per kW", p_works: "Inverter e lavori, fissi", p_credit: "Detrazione fiscale, percentuale", p_rate: "Tasso di sconto, percentuale",
    settings_link: "Cambia i valori di partenza nelle opzioni dell'integrazione",
    compare: "Piani a confronto", compare_help: "Con gli stessi prezzi e gli stessi consumi. Tocca un piano per usarlo.", plan_size: "{kwp} di pannelli, {kwh} di batteria", cmp_covered: "coperto", cmp_year: "all'anno", cmp_invest: "da investire", cmp_payback: "per rientrare",
    m_consumption_sensor: "Manca un sensore dei consumi: configura la dashboard Energia o scegli il sensore della rete nell'integrazione. Uso una casa tipica.",
    m_consumption_history: "Ci sono meno di due settimane di consumi registrati: per ora uso una casa tipica.",
    m_arrays: "Home Assistant misura la produzione solare, ma i pannelli non sono descritti: aggiungili nell'integrazione per risultati migliori.",
    m_batteries: "Home Assistant misura una batteria che non è descritta: aggiungila nell'integrazione, altrimenti i valori di oggi sono sbagliati.",
    m_costs: "Mancano alcuni prezzi: scrivi in Costi quelli dell'energia e dell'impianto.",
    m_room_cost: "Una stanza di questo piano non ha un costo: scrivilo nell'integrazione, oppure zero se non costa nulla.", room_no_cost: "costo non indicato",
    sun_unavailable: "PVGIS, l'archivio del sole, ora non risponde. Queste sono stime grossolane (circa 25% in più o in meno); riproverò più tardi.",
    sun_not_covered: "PVGIS non copre la tua zona. Queste sono stime grossolane: scrivi le rese mensili nelle opzioni dell'integrazione.",
    sun_bad_answer: "PVGIS ha mandato una risposta che non si può leggere. Queste sono stime grossolane; riproverò più tardi.",
    foot_measured: "Calcolo ora per ora su {n} giorni di consumi misurati.", foot_typical: "Calcolo ora per ora su una casa tipica da {v} all'anno.",
    foot_pvgis: "Sole: PVGIS {database}.", foot_manual: "Sole: rese mensili scritte da te.", foot_estimate: "Sole: stima.",
    foot_prices: "Prezzi e costi sono stime: chiedi sempre un preventivo.", reload: "Rileggi i dati",
    no_unit: "unità", sides: ["nord", "nord-est", "est", "sud-est", "sud", "sud-ovest", "ovest", "nord-ovest"],
    editor_entry_id: "Voce di Energy Bills", editor_title: "Titolo", editor_tab: "Prima pagina mostrata",
  },
};

const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

/* Texts, numbers and money in the person's language and number format. */
class Words {
  constructor(hass) {
    this.language = hass?.locale?.language || hass?.language || "en";
    this.text = TEXT[this.language.split("-")[0]] || TEXT.en;
    const styles = { comma_decimal: ["en-US", "en"], decimal_comma: ["de", "es", "it"], space_comma: ["fr", "sv", "cs"], system: undefined };
    const format = hass?.locale?.number_format;
    this.locale = format in styles ? styles[format] : this.language;
    this.grouping = format === "none" ? false : "always";
    this.currency = hass?.config?.currency || "EUR";
  }
  t(key, vars = {}) { return (this.text[key] ?? TEXT.en[key]).replace(/\{(\w+)\}/g, (_, name) => vars[name] ?? ""); }
  num(v, digits = 0, unit = "") {
    const text = new Intl.NumberFormat(this.locale, { useGrouping: this.grouping, minimumFractionDigits: digits, maximumFractionDigits: digits }).format(Math.abs(v) < 0.5 / 10 ** digits ? 0 : v);
    return unit ? `${text}\u00A0${unit}` : text;
  }
  money(v, digits = 0, sign = "auto") {
    return new Intl.NumberFormat(this.locale, { style: "currency", currency: this.currency, useGrouping: this.grouping, minimumFractionDigits: digits, maximumFractionDigits: digits, signDisplay: sign }).format(Math.abs(v) < 0.5 / 10 ** digits ? 0 : v);
  }
  percent(v) { return new Intl.NumberFormat(this.locale, { style: "percent", maximumFractionDigits: 0 }).format(v / 100); }
  month(m, style) { return new Intl.DateTimeFormat(this.language, { month: style, timeZone: "UTC" }).format(new Date(Date.UTC(2023, m, 15))); }
  day(d) { return new Intl.DateTimeFormat(this.language, { day: "numeric", month: "long", timeZone: "UTC" }).format(new Date(Date.UTC(2023, 0, 1 + d))); }
  side(azimuth) { return this.text.sides[Math.round(azimuth / 45) % 8]; }
  currencySymbol() { return new Intl.NumberFormat(this.locale, { style: "currency", currency: this.currency }).formatToParts(1).find((p) => p.type === "currency").value; }
}

/* Update the page in place: a slider being dragged or a field being typed in stays the same element. */
function morph(a, b) {
  if (a.nodeType !== b.nodeType || a.nodeName !== b.nodeName) return a.replaceWith(b);
  if (a.nodeType === 3) { if (a.data !== b.data) a.data = b.data; return; }
  if (a.nodeType !== 1) return;
  for (const { name } of [...a.attributes]) if (!b.hasAttribute(name)) a.removeAttribute(name);
  for (const { name, value } of [...b.attributes]) if (a.getAttribute(name) !== value) a.setAttribute(name, value);
  if (a.nodeName === "INPUT") {
    if (a.type === "checkbox") a.checked = b.hasAttribute("checked");
    else if (a.type === "range" ? a.value !== b.getAttribute("value") : a.getRootNode().activeElement !== a) a.value = b.getAttribute("value");
  }
  const x = [...a.childNodes], y = [...b.childNodes];
  y.forEach((n, i) => (x[i] ? morph(x[i], n) : a.appendChild(n)));
  x.slice(y.length).forEach((n) => n.remove());
  if (a.nodeName === "SELECT") a.value = b.value;
}

const TABS = ["results", "panels", "battery", "climate", "costs", "compare"];
const PRICE_KEYS = ["electricity_price", "fuel_price"];
const Base = globalThis.HTMLElement ?? class {};

class EnergyBillsPvPlannerCard extends Base {
  constructor() {
    super();
    this.attachShadow({ mode: "open" }).innerHTML = `<style>${CSS}</style><div class="page"></div>`;
    this._config = {};
    this._plan = emptyPlan();
    this._status = "idle";
    this._view = { tab: "results", kind: "average", month: String(new Date().getMonth()), hour: "19" };
    this._requested = new Set();
    this._listen();
  }
  static getStubConfig() { return {}; }
  static getConfigElement() { return document.createElement(EDITOR_TAG); }
  setConfig(config) {
    const before = this._config.entry_id;
    this._config = { ...(config || {}) };
    if (TABS.includes(this._config.tab)) this._view.tab = this._config.tab;
    if (this._status !== "idle" && before !== this._config.entry_id) this._load();
    this._draw();
  }
  getCardSize() { return 18; }
  getGridOptions() { return { columns: "full", rows: "auto", min_columns: 6 }; }

  set hass(hass) {
    const old = this._hass;
    this._hass = hass;
    this.toggleAttribute("dark", !!hass.themes?.darkMode);
    if (this._status === "idle") this._load();
    else if (old?.locale !== hass.locale || old?.language !== hass.language || old?.config?.currency !== hass.config?.currency) this._draw();
  }
  connectedCallback() { this._draw(); }
  disconnectedCallback() { clearTimeout(this._planeTimer); }

  /* ---- data ---- */
  _entry() { return this._config.entry_id ? { entry_id: this._config.entry_id } : {}; }
  async _load() {
    const turn = (this._turn = (this._turn || 0) + 1);
    this._status = "loading";
    this._draw();
    try {
      const data = await this._hass.callWS({ type: `${DOMAIN}/pv/data`, ...this._entry() });
      const key = `${DOMAIN}_pv_plan_${data.entry_id}`;
      const isNew = key !== this._planKey;
      const saved = isNew ? await this._hass.callWS({ type: "frontend/get_user_data", key }).catch(() => null) : null;
      if (turn !== this._turn) return;
      this._planKey = key;
      this._data = data;
      this._model = buildModel(data);
      this._requested.clear();
      if (isNew) this._plan = cleanPlan(saved?.value);
      this._examples = examples(this._model, data.reference);
      this._status = "ready";
      this._needPlanes();
    } catch (err) {
      if (turn !== this._turn) return;
      this._status = err?.code === "not_found" ? "no_entry" : "failed";
      if (this._status === "failed") console.warn(`${CARD_TAG}:`, err);
    }
    this._draw();
  }
  /* Ask for the sun of planned directions, a moment after the last change of the slider. */
  _needPlanes() {
    clearTimeout(this._planeTimer);
    const wanted = this._plan.arrays.filter((a) => !this._model.planes.has(planeKey(a.tilt, a.azimuth)));
    this._waiting = wanted.length > 0;
    if (!wanted.length) return;
    this._planeTimer = setTimeout(async () => {
      const model = this._model;
      for (const { tilt, azimuth } of wanted) {
        const key = planeKey(tilt, azimuth);
        if (this._requested.has(key)) continue;
        this._requested.add(key);
        try {
          const plane = await this._hass.callWS({ type: `${DOMAIN}/pv/plane`, ...this._entry(), tilt, azimuth });
          if (model !== this._model) return;
          addPlane(model, key, plane);
          this._data.planes[key] = plane;
        } catch (err) {
          console.warn(`${CARD_TAG}:`, err);
          this._requested.delete(key);
        }
      }
      this._waiting = this._plan.arrays.some((a) => !model.planes.has(planeKey(a.tilt, a.azimuth)));
      this._draw();
    }, 500);
  }
  _change(patch) {
    this._plan = { ...this._plan, ...patch };
    if (patch.arrays) this._needPlanes();
    this._savePlan();
    this._draw();
  }
  _savePlan() {
    clearTimeout(this._saveTimer);
    const { _planKey: key, _plan: value, _hass: hass } = this;
    this._saveTimer = setTimeout(() => hass.callWS({ type: "frontend/set_user_data", key, value }).catch(() => {}), 1000);
  }

  /* ---- drawing ---- */
  _draw() {
    if (!this._hass || !this.isConnected) return;
    const w = (this._w = new Words(this._hass)), page = document.createElement("div");
    page.className = "page";
    const title = this.hasAttribute("popup") ? "" : `<h1>${esc(this._config.title || w.t("title"))}</h1>`;
    page.innerHTML = title + (this._status === "ready" ? this._body() : this._placeholder());
    morph(this.shadowRoot.querySelector(".page"), page);
    /* On a phone the active choice may sit outside the scrolling row. */
    const shown = `${this._current}|${this._view.tab}`;
    if (this._status !== "ready" || this._shown === shown) return;
    this._shown = shown;
    this.shadowRoot.querySelectorAll(".chips [aria-pressed=true],.tabs [aria-selected=true]").forEach((b) => { b.parentNode.scrollLeft = b.offsetLeft - b.parentNode.offsetLeft - 40; });
  }
  _placeholder() {
    const t = (k) => this._w.t(k);
    if (this._status === "failed") return `<section class="empty"><p>${t("failed")}</p><button class="btn" data-act="reload">${t("retry")}</button></section>`;
    return `<section class="empty"><p>${t(this._status === "no_entry" ? "no_entry" : "loading")}</p></section>`;
  }
  _body() {
    const w = this._w, t = w.t.bind(w), plan = this._plan, model = this._model, tab = this._view.tab;
    const base = simulate(model, emptyPlan(plan.money)), sim = simulate(model, plan), money = finance(model, plan, base, sim);
    this._current = this._currentExample();
    const example = (id) => `<button data-example="${id}" aria-pressed="${id === this._current}">${t(`ex_${id}`)}</button>`;
    const chips = [...this._examples.map((x) => x.id), ...(this._current === "custom" ? ["custom"] : [])].map(example).join("");
    const saves = money.savings >= -0.5;
    return `<div class="chips" role="group" aria-label="${t("examples")}">${chips}</div>${this._notices(money)}
      <div class="result four">${this.fact(w.percent(sim.autonomy), t("covered", { today: w.percent(base.autonomy) }))}${this.fact(w.money(Math.abs(money.savings)), t(saves ? "saved" : "more_cost"))}${this.fact(this.invest(money), t(money.credit > 0 ? "invest" : "invest_plain"))}${this.fact(this.years(money), t("payback"))}</div>
      <div class="tabs" role="tablist">${TABS.map((k) => `<button role="tab" aria-selected="${k === tab}" data-tab="${k}">${t(`tab_${k}`)}</button>`).join("")}</div>
      <div role="tabpanel">${this[`_tab_${tab}`](base, sim, money)}</div>${this._foot()}`;
  }
  _currentExample() {
    const additions = (plan) => JSON.stringify({ ...emptyPlan(), ...plan, money: {} });
    const mine = additions(this._plan);
    return this._examples.find((x) => additions(x.patch) === mine)?.id || "custom";
  }
  _notices(money) {
    const t = (k) => this._w.t(k), error = Object.values(this._data.planes).find((p) => p.error)?.error;
    const costsSet = ["cost_per_kwp", "electricity_price"].every((key) => (this._plan.money[key] ?? this._data.settings[key]) > 0);
    const missing = new Set(this._data.missing);
    if (costsSet) missing.delete("costs");
    if (money.systemUnpriced) missing.add("costs");
    if (money.roomUnpriced) missing.add("room_cost");
    const list = [...missing].map((k) => t(`m_${k}`));
    if (error) list.unshift(t(`sun_${error}`));
    return list.length ? `<div class="notices">${list.map((x) => `<p class="notice">${x}</p>`).join("")}</div>` : "";
  }
  _foot() {
    const w = this._w, u = this._data.usage, plane = Object.values(this._data.planes)[0];
    const use = u.measured_days ? w.t("foot_measured", { n: w.num(u.measured_days) }) : w.t("foot_typical", { v: w.num(sum(u.load), 0, "kWh") });
    return `<p class="note end">${use} ${w.t(`foot_${plane.source}`, { database: esc([plane.database, plane.year].filter(Boolean).join(", ")) })} ${w.t("foot_prices")} <button class="link" data-act="reload">${w.t("reload")}</button></p>`;
  }
  invest(money) { return money.unpriced ? "–" : this._w.money(money.net); }
  years(money) { return money.unpriced ? "–" : money.total < 1 ? (money.savings >= 0.5 ? this._w.t("at_once") : "–") : money.payback === null ? this._w.t("never") : this._w.t("years", { n: this._w.num(money.payback, 1) }); }
  fact(v, text) { return `<div class="big"><b>${v}</b><span>${text}</span></div>`; }
  row(name, help, value) { return `<div class="row"><div class="txt"><b>${name}</b>${help ? `<span>${help}</span>` : ""}</div><div class="ctl">${value}</div></div>`; }
  slider(target, value, name, help, min, max, step, show) {
    const v = clamp(value, min, Math.max(max, value)), top = Math.max(max, value), q = ((v - min) / (top - min)) * 100;
    return `<div class="row wide"><div class="slide"><b>${name}</b><output>${show(v)}</output></div>${help ? `<span class="help">${help}</span>` : ""}<input type="range" min="${min}" max="${top}" step="${step}" value="${v}" data-set="${target}" aria-label="${esc(name)}" aria-valuetext="${esc(show(v))}" style="--q:${q}%"></div>`;
  }
  check(attr, on, name, help = "") { return `<label class="row check"><span class="txt"><b>${name}</b>${help ? `<span>${help}</span>` : ""}</span><input type="checkbox" ${attr} ${on ? "checked" : ""}></label>`; }
  price(key, name, unit) {
    const v = this._plan.money[key] ?? this._data.settings[key];
    return `<label class="row field"><span class="txt"><b>${name}</b></span><span class="box"><input type="number" inputmode="decimal" min="0" step="any" value="${Number(Number(v).toFixed(4))}" data-money="${key}"><small>${esc(unit)}</small></span></label>`;
  }
  legend(items) { return `<p class="legend">${items.map(([c, text]) => `<span class="${c}">${text}</span>`).join("")}</p>`; }
  detail(items) { return `<div class="detail">${items.map(([c, v, text]) => `<div class="${c}"><b>${v}</b><span>${text}</span></div>`).join("")}</div>`; }

  /* Stacked columns in HTML: labels stay readable on a phone. */
  columns(key, items, fmt, every = 1) {
    const total = (i) => sum(i.segs.map(([, v]) => v)), max = Math.max(...items.map((i) => Math.max(total(i), i.mark || 0)), 1e-9);
    const raw = max / 4, mag = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((m) => m >= raw * 0.999), lines = Math.max(1, Math.ceil(max / step - 1e-9)), top = lines * step, selected = this._view[key];
    return `<div class="chart"><div class="axis">${Array.from({ length: lines + 1 }, (_, i) => `<span style="bottom:${(i / lines) * 100}%">${fmt(i * step)}</span>`).join("")}</div>
      <div class="cols" style="--lines:${lines}">${items.map((i, n) => `<button data-col="${key}" data-id="${i.id}" aria-pressed="${selected === i.id}" aria-label="${esc(`${i.label}: ${fmt(total(i))}`)}"><span class="stack">${i.mark > 0 ? `<u style="bottom:${(i.mark / top) * 100}%"></u>` : ""}${i.segs.map(([c, v]) => (v / top > 0.001 ? `<i class="${c}" style="height:${(v / top) * 100}%"></i>` : "")).join("")}</span><small class="${n % every ? "skip" : ""}">${i.short}</small></button>`).join("")}</div></div>`;
  }

  _tab_results(base, sim) {
    const w = this._w, t = w.t.bind(w), v = this._view, kwh = (x) => w.num(x, 0, "kWh"), kw = (x) => w.num(x, 1, "kW"), today = (x) => t("today_is", { v: x });
    const mi = Number(v.month), m = sim.months[mi], bm = base.months[mi], p = m.profiles[v.kind], bp = bm.profiles[v.kind], h = Number(v.hour), a = sim.annual, b = base.annual;
    const byAutonomy = sim.months.map((x, i) => i).sort((i, j) => sim.months[i].autonomy - sim.months[j].autonomy), hard = byAutonomy[0], best = byAutonomy[11];
    const peak = Math.max(...p.load, ...p.production), digits = peak < 2 ? 2 : 1;
    const monthRow = (key, i) => this.row(t(key), `${w.month(i, "long")}. ${today(w.percent(base.months[i].autonomy))}`, `<b>${w.percent(sim.months[i].autonomy)}</b>`);
    const unit = esc(this._data.settings.fuel_unit);
    return `<section><h2>${t("by_month")}</h2><p class="note">${t("by_month_help")}</p>${this.legend([["grid", t("grid")], ["bat", t("battery")], ["sun", t("sun")], ["line", t("produced")]])}
        ${this.columns("month", sim.months.map((x, i) => ({ id: String(i), label: w.month(i, "long"), short: w.month(i, "short"), mark: x.production, segs: [["grid", x.gridImport], ["bat", x.discharge], ["sun", x.direct]] })), (x) => w.num(x, 0))}
        ${this.detail([["", w.month(mi, "long"), t("covered_month", { now: w.percent(m.autonomy), today: w.percent(bm.autonomy) })], ["grid", kwh(m.gridImport), t("from_grid", { today: kwh(bm.gridImport) })], ["sun", kwh(m.production), t("from_panels")], ["", kwh(m.gridExport), t("to_grid")]])}</section>
      <section class="gap"><div class="head"><h2>${t("typical_day", { month: w.month(mi, "long") })}</h2><div class="seg" role="radiogroup" aria-label="${t("kind")}">${["cloudy", "average", "sunny"].map((k) => `<button role="radio" aria-checked="${k === v.kind}" data-kind="${k}">${t(`kind_${k}`)}</button>`).join("")}</div></div>
        ${this.legend([["grid", t("grid")], ["sun", t("sun_battery")], ["line", t("produced")]])}
        ${this.columns("hour", p.load.map((l, i) => ({ id: String(i), label: t("hour", { h: i }), short: String(i).padStart(2, "0"), mark: p.production[i], segs: [["grid", p.gridImport[i]], ["sun", Math.max(0, l - p.gridImport[i])]] })), (x) => w.num(x, digits), 3)}
        ${this.detail([["", t("hour", { h: String(h).padStart(2, "0") }), t("house_uses", { v: kw(p.load[h]) })], ["grid", kw(p.gridImport[h]), t("from_grid", { today: kw(bp.gridImport[h]) })], ["sun", kw(p.production[h]), t("panels_make")], ...(sim.battery.kwh ? [["bat", w.percent(p.level[h]), t("battery_level", { today: base.battery.kwh ? w.percent(bp.level[h]) : "–" })]] : [])])}</section>
      <div class="two"><section><h2>${t("year")}</h2>${this.row(t("r_grid"), today(kwh(b.gridImport)), `<b>${kwh(a.gridImport)}</b>`)}${this.row(t("r_made"), today(kwh(b.production)), `<b>${kwh(a.production)}</b>`)}${this.row(t("r_sold"), today(kwh(b.gridExport)), `<b>${kwh(a.gridExport)}</b>`)}${a.lost > 1 ? this.row(t("r_lost"), t("r_lost_help"), `<b>${kwh(a.lost)}</b>`) : ""}${this.row(t("r_use"), t("r_use_help"), `<b>${kwh(a.load)}</b>`)}</section>
        <section><h2>${t("independence")}</h2>${monthRow("r_best", best)}${monthRow("r_worst", hard)}${this.row(t("r_worst_day"), w.day(sim.worstDay.day), `<b>${t("from_the_grid", { v: kwh(sim.worstDay.gridImport) })}</b>`)}${a.production > 0 ? this.row(t("r_self"), today(w.percent(base.selfConsumption)), `<b>${w.percent(sim.selfConsumption)}</b>`) : ""}${sim.fuelSaved > 0 ? this.row(t("r_fuel"), t("r_fuel_help", { v: w.num(sim.fuel, 0, unit) }), `<b>${w.num(sim.fuelSaved, 0, unit)}</b>`) : ""}</section></div>`;
  }
  _tab_panels(_base, sim) {
    const w = this._w, t = w.t.bind(w), plan = this._plan, model = this._model, kwp = (v) => w.num(v, 1, "kWp");
    const yearly = (a) => sum(planeOf(model, a).monthly) * (1 - (a.loss ?? NEW_ARRAY_LOSS) / 100);
    const known = (a) => model.planes.has(planeKey(a.tilt, a.azimuth));
    const have = model.arrays.map((a) => this.check(`data-array="${esc(a.id)}"`, !plan.removed.includes(a.id), `${t("keep", { name: esc(a.name) })}, ${kwp(a.kwp)}`, t("array_help", { tilt: w.num(a.tilt), side: w.side(a.azimuth), v: w.num(yearly(a) * a.kwp, 0, "kWh") }))).join("");
    const groups = plan.arrays.map((a, i) => `<div class="group"><div class="head"><h3>${t("array_n", { n: i + 1 })}</h3><button class="link" data-remove="${i}">${t("remove")}</button></div>
      ${this.slider(`array.${i}.kwp`, a.kwp, t("power"), "", 0.5, 30, 0.5, kwp)}${this.slider(`array.${i}.tilt`, a.tilt, t("tilt"), t("tilt_help"), 0, 90, 5, (v) => `${w.num(v)}°`)}${this.slider(`array.${i}.azimuth`, a.azimuth, t("facing"), known(a) ? t("yield", { v: w.num(yearly(a), 0, "kWh") }) : t("reading_plane"), 0, 345, 15, (v) => `${w.side(v)}, ${w.num(v)}°`)}</div>`).join("");
    return `<div class="two"><section><h2>${t("your_panels")}</h2>${have || `<p class="note">${t("no_panels")}</p>`}<h2 class="next">${t("production")}</h2>${this.legend([["old", t("have")], ["sun", t("planned")]])}
        ${this.columns("month", sim.months.map((x, i) => ({ id: String(i), label: w.month(i, "long"), short: w.month(i, "short"), segs: [["old", x.existing], ["sun", x.planned]] })), (x) => w.num(x, 0))}
        ${this.detail([["", w.month(Number(this._view.month), "long"), ""], ["old", w.num(sim.months[this._view.month].existing, 0, "kWh"), t("have")], ["sun", w.num(sim.months[this._view.month].planned, 0, "kWh"), t("planned")]])}</section>
      <section><h2>${t("new_panels")}</h2>${groups}<button class="btn add" data-act="add">${t("add_panels")}</button></section></div>`;
  }
  _tab_battery(base, sim) {
    const w = this._w, t = w.t.bind(w), plan = this._plan, s = this._data.settings, kwh = (v) => w.num(v, 1, "kWh"), kw = (v) => w.num(v, 1, "kW");
    const inverter = plan.inverterKw ?? s.inverter_kw;
    return `<div class="two"><section><h2>${t("battery_inverter")}</h2>${this.slider("batteryKwh", plan.batteryKwh, t("battery_new"), base.battery.kwh ? t("battery_have", { v: kwh(base.battery.kwh) }) : t("battery_none"), 0, 60, 1, kwh)}
        ${plan.batteryKwh ? this.slider("batteryKw", plan.batteryKw, t("battery_power"), "", 0, 20, 0.5, (v) => (v ? kw(v) : t("auto_power", { v: kw(plan.batteryKwh / NEW_BATTERY_HOURS) }))) : ""}
        ${this.slider("inverterKw", inverter, t("inverter"), t("inverter_help"), 0, 30, 0.5, (v) => (v ? kw(v) : t("no_limit")))}</section>
      <section><h2>${t("car")}</h2>${this.slider("carKm", plan.carKm, t("car_km"), plan.carKm ? t("car_use", { v: w.num((plan.carKm / 100) * s.ev_kwh_per_100km, 0, "kWh") }) : "", 0, 40000, 1000, (v) => (v ? t("car_km_v", { v: w.num(v) }) : t("car_none")))}
        ${this._model.hasCar ? this.check('data-check="carMove"', plan.carMove, t("car_move")) : ""}
        ${plan.carKm || plan.carMove ? this.slider("carSun", plan.carSun, t("car_sun"), t("car_sun_help"), 0, 100, 5, (v) => w.percent(v)) : ""}
        ${this.slider("extraKwhDay", plan.extraKwhDay, t("other_use"), "", -10, 20, 0.5, (v) => (v ? t("per_day", { v: `${v > 0 ? "+" : ""}${kwh(v)}` }) : t("as_now")))}</section></div>`;
  }
  _tab_climate(_base, sim) {
    const w = this._w, t = w.t.bind(w), plan = this._plan, loads = this._model.loads, kw = (v) => w.num(v, 1, "kW");
    const rooms = loads.map((r) => this.check(`data-room="${esc(r.id)}"`, plan.rooms.includes(r.id), esc(r.name), t("room_help", { heat: kw(r.heating_kw), cool: kw(r.cooling_kw), cost: typeof r.cost === "number" ? w.money(r.cost) : t("room_no_cost") }))).join("");
    const chosen = loads.filter((r) => plan.rooms.includes(r.id)), heats = plan.heatingKw > 0 || chosen.some((r) => r.heating_kw), cools = plan.coolingKw > 0 || chosen.some((r) => r.cooling_kw);
    return `<div class="two"><section><h2>${t("climate_rooms")}</h2><p class="note">${t(loads.length ? "climate_rooms_help" : "no_rooms")}</p>${rooms}
        ${this.slider("heatingKw", plan.heatingKw, t("other_heating"), "", 0, 20, 0.5, kw)}${this.slider("coolingKw", plan.coolingKw, t("other_cooling"), "", 0, 20, 0.5, kw)}</section>
      <section><h2>${t("how_used")}</h2>${heats || cools ? "" : `<p class="note">${t("as_now")}</p>`}
        ${heats ? this.slider("heatingUse", plan.heatingUse, t("heating_use"), "", 0, 100, 5, (v) => w.percent(v)) + this.slider("scop", plan.scop, t("scop"), t("scop_help"), 2, 6, 0.1, (v) => w.num(v, 1)) : ""}
        ${cools ? this.slider("coolingUse", plan.coolingUse, t("cooling_use"), "", 0, 150, 5, (v) => w.percent(v)) + this.slider("seer", plan.seer, t("seer"), "", 2, 9, 0.1, (v) => w.num(v, 1)) : ""}
        ${heats || cools ? this.row(t("heat_made"), t("uses", { v: w.num(sim.annual.climate, 0, "kWh") }), `<b>${w.num(sim.heatKwh, 0, "kWh")}</b>`) : ""}
        ${heats && !sim.fuelSaved && plan.heatingUse ? `<p class="note">${t("fuel_unknown")}</p>` : ""}</section></div>`;
  }
  _tab_costs(base, sim, money) {
    const w = this._w, t = w.t.bind(w), s = { ...this._data.settings, ...this._plan.money }, sign = w.currencySymbol(), row = (key, v) => (v >= 0.5 ? this.row(t(key), "", `<b>${w.money(v)}</b>`) : "");
    const today = (v) => t("today_is", { v: w.money(v) }), prices = this._data.prices, unit = esc(s.fuel_unit || t("no_unit"));
    const selected = this._tariff(), option = (id, name) => `<option value="${esc(id)}" ${id === selected ? "selected" : ""}>${esc(name)}</option>`;
    const rate = s.discount_rate ? ` ${t("c_value_rate", { v: w.num(s.discount_rate, 1, "%") })}` : "";
    return `<div class="two"><section><h2>${t("investment")}</h2>${money.total < 0.5 && !money.unpriced ? `<p class="note">${t("no_expense")}</p>` : ""}${row("c_panels", money.panels)}${row("c_battery", money.storage)}${row("c_climate", money.climate)}${row("c_works", money.works)}${money.unpriced ? this.row(t("c_total"), "", "<b>–</b>") : row("c_total", money.total)}
        ${money.credit >= 0.5 ? this.row(t("c_credit"), t("c_credit_help", { v: w.money(money.credit / s.tax_credit_years), n: s.tax_credit_years }), `<b>${w.money(-money.credit)}</b>`) : ""}
        ${this.row(t("c_value", { n: s.horizon_years }), t("c_value_help") + rate, money.unpriced ? "<b>–</b>" : `<b class="${money.value >= -0.5 ? "good" : "bad"}">${w.money(money.value, 0, "exceptZero")}</b>`)}</section>
      <section><h2>${t("yearly")}</h2>${this.row(t("y_electricity"), today(base.costs.electricity), `<b>${w.money(sim.costs.electricity)}</b>`)}${s.fuel_yearly ? this.row(t("y_fuel"), today(base.costs.fuel), `<b>${w.money(sim.costs.fuel)}</b>`) : ""}${sim.costs.carFuel ? this.row(t("y_car"), "", `<b>${w.money(sim.costs.carFuel)}</b>`) : ""}${this.row(t("y_sold"), today(base.costs.export), `<b>${w.money(-sim.costs.export)}</b>`)}${this.row(t("y_total"), t("y_total_help", { v: w.money(base.yearlyCost) }), `<b>${w.money(sim.yearlyCost)}</b>`)}</section>
      <section><h2>${t("prices")}</h2>${prices.length ? `<div class="row wide"><label><b>${t("tariff")}</b><select data-tariff>${prices.map((p) => option(p.id, p.name || t(`tariff_${p.id}`))).join("")}${option("custom", t("tariff_custom"))}</select></label></div>` : ""}
        ${this.price("electricity_price", t("p_electricity"), sign)}${this.price("export_price", t("p_export"), sign)}${s.fuel_yearly ? this.price("fuel_price", t("p_fuel", { unit }), sign) : ""}</section>
      <section><h2>${t("system_costs")}</h2>${this.price("cost_per_kwp", t("p_kwp"), sign)}${this.price("cost_per_battery_kwh", t("p_battery"), sign)}${this.price("cost_per_heat_pump_kw", t("p_heat_pump"), sign)}${this.price("fixed_cost", t("p_works"), sign)}${this.price("tax_credit_percent", t("p_credit"), "%")}${this.price("discount_rate", t("p_rate"), "%")}
        <p class="note"><a class="link" href="/config/integrations/integration/${DOMAIN}">${t("settings_link")}</a></p></section></div>`;
  }
  _tab_compare(base, sim, money) {
    const w = this._w, t = w.t.bind(w), cell = (v, text) => `<span><b>${v}</b><small>${text}</small></span>`;
    const rows = this._examples.map((x) => {
      if (x.id === this._current) return { id: x.id, sim, money };
      const plan = { ...emptyPlan(this._plan.money), ...x.patch }, result = simulate(this._model, plan);
      return { id: x.id, sim: result, money: finance(this._model, plan, base, result) };
    });
    if (this._current === "custom") rows.unshift({ id: "custom", sim, money });
    return `<section><h2>${t("compare")}</h2><p class="note">${t("compare_help")}</p>${rows.map((r) => `<button class="scenario" data-example="${r.id}" aria-pressed="${r.id === this._current}"><span class="name"><b>${t(`ex_${r.id}`)}</b><small>${t(`ex_${r.id}_help`)}</small><small>${t("plan_size", { kwp: w.num(r.sim.kwp, 1, "kWp"), kwh: w.num(r.sim.battery.kwh, 1, "kWh") })}</small></span>${cell(w.percent(r.sim.autonomy), t("cmp_covered"))}${cell(w.money(r.money.savings, 0, "exceptZero"), t("cmp_year"))}${cell(this.invest(r.money), t("cmp_invest"))}${cell(this.years(r.money), t("cmp_payback"))}</button>`).join("")}</section>`;
  }
  /* Which contract the prices now in use come from. */
  _tariff() {
    const s = { ...this._data.settings, ...this._plan.money };
    const same = (a, b) => a === null || a === undefined || Math.abs(a - b) < 1e-9;
    return this._data.prices.find((p) => same(p.electricity, s.electricity_price) && same(p.gas, s.fuel_price))?.id || "custom";
  }

  /* ---- actions ---- */
  _set(target, value) {
    const [name, index, key] = target.split(".");
    if (name !== "array") return this._change({ [name]: value });
    this._change({ arrays: this._plan.arrays.map((a, i) => (i === Number(index) ? { ...a, [key]: value } : a)) });
  }
  _toggle(key, id, on) { this._change({ [key]: on ? [...this._plan[key], id] : this._plan[key].filter((x) => x !== id) }); }
  _listen() {
    const root = this.shadowRoot;
    root.addEventListener("click", (ev) => {
      const b = ev.target.closest("button");
      if (!b || b.disabled) return;
      const d = b.dataset;
      if (d.act === "reload") return this._load();
      if (d.act === "add") {
        const last = this._plan.arrays.at(-1) || this._data.reference;
        return this._change({ arrays: [...this._plan.arrays, { kwp: 3, tilt: last.tilt, azimuth: last.azimuth }] });
      }
      if (d.remove) return this._change({ arrays: this._plan.arrays.filter((_, i) => i !== Number(d.remove)) });
      if (d.example) {
        const example = this._examples.find((x) => x.id === d.example);
        return example && this._change({ ...emptyPlan(this._plan.money), ...example.patch });
      }
      if (d.tab) this._view.tab = d.tab;
      else if (d.kind) this._view.kind = d.kind;
      else if (d.col) this._view[d.col] = d.id;
      else return;
      this._draw();
    });
    root.addEventListener("input", (ev) => {
      const t = ev.target;
      if (t.dataset.set) return this._set(t.dataset.set, Number(t.value));
      if (t.dataset.money && t.value !== "" && Number(t.value) >= 0) this._change({ money: { ...this._plan.money, [t.dataset.money]: Number(t.value) } });
    });
    root.addEventListener("change", (ev) => {
      const t = ev.target, d = t.dataset;
      if (d.check) return this._change({ [d.check]: t.checked });
      if (d.array) return this._toggle("removed", d.array, !t.checked);
      if (d.room) return this._toggle("rooms", d.room, t.checked);
      if (d.money) {
        /* An emptied field goes back to the value of the options. */
        if (t.value === "") { const { [d.money]: _gone, ...money } = this._plan.money; this._change({ money }); }
        const v = this._plan.money[d.money] ?? this._data.settings[d.money];
        t.value = String(Number(Number(v).toFixed(4)));
        return;
      }
      if (d.tariff === undefined) return;
      const price = this._data.prices.find((p) => p.id === t.value), money = { ...this._plan.money };
      if (!price) return this._draw();
      PRICE_KEYS.forEach((key, i) => { const v = [price.electricity, price.gas][i]; if (typeof v === "number") money[key] = v; });
      this._change({ money });
    });
  }
}

/* Visual editor, built on the form element of Home Assistant. */
class EnergyBillsPvPlannerCardEditor extends Base {
  setConfig(config) { this._config = config; this._draw(); }
  set hass(hass) { this._hass = hass; this._draw(); }
  _draw() {
    if (!this._hass || !this._config) return;
    const w = new Words(this._hass);
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.addEventListener("value-changed", (ev) => {
        ev.stopPropagation();
        const config = Object.fromEntries(Object.entries({ ...this._config, ...ev.detail.value }).filter(([, v]) => v !== "" && v !== undefined && v !== null));
        this.dispatchEvent(new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true }));
      });
      this.append(this._form);
    }
    this._form.hass = this._hass;
    this._form.data = this._config;
    this._form.computeLabel = (item) => w.t(`editor_${item.name}`);
    this._form.schema = [
      { name: "entry_id", selector: { config_entry: { integration: DOMAIN } } },
      { name: "title", selector: { text: {} } },
      { name: "tab", selector: { select: { mode: "dropdown", options: TABS.map((value) => ({ value, label: w.t(`tab_${value}`) })) } } },
    ];
  }
}

const CSS = `
:host{display:block;--ink:var(--primary-text-color,#1c1917);--dim:var(--secondary-text-color,#57534e);--panel:var(--card-background-color,#fff);--line:color-mix(in srgb,var(--ink) 13%,transparent);--wash:color-mix(in srgb,var(--ink) 6%,transparent);
--old:#0369a1;--sun:#4d7c0f;--bat:#7c3aed;--grid:#be3455;--good:#3f6212;--bad:#b91c1c;--warn:#b45309;color:var(--ink);font-family:var(--ha-font-family-body,Roboto,system-ui,sans-serif);font-size:15px;line-height:1.4}
:host([dark]){--old:#38bdf8;--sun:#a3e635;--bat:#a78bfa;--grid:#fb7185;--good:#a3e635;--bad:#f87171;--warn:#fbbf24}
*,*::before,*::after{box-sizing:border-box}
.page{max-width:1080px;margin:0 auto;padding:20px 20px 96px;container-type:inline-size}
button,input,select{font:inherit;color:inherit}
button{background:none;border:0;padding:0;cursor:pointer;-webkit-tap-highlight-color:transparent}
:focus-visible{outline:2px solid var(--old);outline-offset:2px}
h1,h2,h3,p{margin:0}h1{font-size:28px;font-weight:600;line-height:1.15;margin-bottom:14px}h2{font-size:17px;font-weight:600}h3{font-size:16px;font-weight:600}h2.next{margin-top:22px}
.old{--c:var(--old)}.sun{--c:var(--sun)}.bat{--c:var(--bat)}.grid{--c:var(--grid)}.good{color:var(--good)}.bad{color:var(--bad)}
section{background:var(--panel);border-radius:16px;padding:18px 20px;min-width:0}
.two{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px}section+.two,.gap{margin-top:16px}
.head{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:10px;min-height:32px}.group .head{margin:14px 0 0}.group+.btn{margin-top:16px}
.note{color:var(--dim);font-size:13.5px;text-wrap:pretty}.note.end{margin-top:16px}h2+.note,.note+.note{margin-top:2px}
.notices{display:grid;gap:8px;margin-bottom:12px}.notice{border-left:3px solid var(--warn);background:var(--panel);border-radius:10px;padding:10px 14px;font-size:14px;text-wrap:pretty}
.link{font-weight:500;color:var(--ink);text-decoration:underline;text-decoration-color:color-mix(in srgb,var(--ink) 35%,transparent);text-underline-offset:4px;font-size:14px;padding:8px 0}.link:hover{text-decoration-color:currentColor}.note .link{padding:0;font-size:inherit}
.btn{min-height:44px;padding:0 18px;border-radius:12px;background:var(--wash);font-weight:500}.btn:hover{background:var(--line)}.btn.add{width:100%;margin-top:12px}
.row{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:12px 0;border-top:1px solid var(--line)}
h2+.row,.head+.row{border-top:0}.row.wide{display:block}
.txt{min-width:0}.txt b{font-weight:500}.txt span,.help{display:block;color:var(--dim);font-size:13.5px;text-wrap:pretty}
.ctl{font-variant-numeric:tabular-nums;white-space:nowrap}.ctl b{font-weight:600}
.row.check,.row.field{cursor:pointer}.row.check input{flex:none;width:24px;height:24px;accent-color:var(--ink)}
.box{flex:none;display:flex;align-items:center;gap:8px}.box input{width:112px;text-align:right}.box small{min-width:16px;color:var(--dim);font-size:14px}
.seg{display:flex;background:var(--wash);border-radius:12px;padding:3px}.seg button{min-height:38px;padding:4px 14px;border-radius:9px;color:var(--dim)}
.seg [aria-checked=true]{background:var(--panel);color:var(--ink);font-weight:600;box-shadow:0 1px 3px rgb(0 0 0/.22)}:host([dark]) .seg [aria-checked=true]{background:color-mix(in srgb,var(--ink) 20%,var(--panel))}
.legend{display:flex;flex-wrap:wrap;gap:4px 18px;font-size:13.5px;color:var(--dim);margin-top:6px}
.legend span::before{content:"";display:inline-block;width:10px;height:10px;border-radius:3px;background:var(--c);margin-right:7px}.legend .line::before{height:2px;width:16px;vertical-align:4px;background:var(--ink)}
.chart{--h:220px;display:grid;grid-template-columns:auto minmax(0,1fr);gap:0 10px;margin-top:14px}
.axis{position:relative;height:var(--h);min-width:38px}.axis span{position:absolute;right:0;transform:translateY(50%);font-size:12.5px;color:var(--dim);font-variant-numeric:tabular-nums;white-space:nowrap}
.cols{display:flex;gap:clamp(2px,.6cqw,8px);height:calc(var(--h) + 28px);background:repeating-linear-gradient(to top,var(--line) 0 1px,transparent 1px calc(var(--h)/var(--lines))) 0 0/100% var(--h) no-repeat;border-top:1px solid var(--line)}
.cols button{flex:1;min-width:0;display:flex;flex-direction:column;position:relative}
.stack{position:relative;height:var(--h);display:flex;flex-direction:column-reverse;gap:2px;border-radius:6px 6px 0 0;padding:0 8%}
.stack i{background:var(--c);border-radius:3px;min-height:2px;flex:0 1 auto}.stack u{position:absolute;left:0;right:0;height:2px;background:var(--ink);z-index:1}
.cols button:hover .stack,.cols [aria-pressed=true] .stack{background:var(--wash)}
.cols small{font-size:12px;line-height:1.25;text-align:center;color:var(--dim);padding-top:6px;white-space:nowrap;align-self:center;font-variant-numeric:tabular-nums}.cols [aria-pressed=true] small{color:var(--ink);font-weight:600}
.detail{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:12px;margin-top:12px;padding-top:14px;border-top:1px solid var(--line)}
.detail b{display:block;font-size:19px;font-weight:600;font-variant-numeric:tabular-nums}.detail b::first-letter,.txt span::first-letter{text-transform:uppercase}.detail [class]:not([class=""]) b{color:var(--c)}.detail span{color:var(--dim);font-size:13.5px}
.big b{display:block;font-size:30px;font-weight:600;line-height:1.2;font-variant-numeric:tabular-nums;white-space:nowrap}.big span{display:block;color:var(--dim);font-size:13.5px;line-height:1.3}
.result{position:sticky;top:0;z-index:3;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));align-items:start;gap:8px 20px;background:var(--primary-background-color,var(--panel));padding:8px 0 12px}
.chips{display:flex;gap:8px;overflow-x:auto;scrollbar-width:none;margin-bottom:12px}.chips button{flex:none;min-height:42px;padding:0 16px;border-radius:21px;border:1px solid var(--line);background:var(--panel)}.chips [aria-pressed=true]{border-color:var(--ink);box-shadow:inset 0 0 0 1px var(--ink)}
.tabs{display:flex;gap:4px;overflow-x:auto;scrollbar-width:none;border-bottom:1px solid var(--line);margin-bottom:16px}.chips::-webkit-scrollbar,.tabs::-webkit-scrollbar{display:none}
.tabs button{flex:none;min-height:46px;padding:0 14px;color:var(--dim);border-bottom:3px solid transparent}.tabs [aria-selected=true]{color:var(--ink);font-weight:600;border-color:var(--ink)}.tabs button:focus-visible,.chips button:focus-visible{outline-offset:-3px}
.slide{display:flex;justify-content:space-between;gap:12px}.slide b{font-weight:500}.slide output{font-weight:600;font-variant-numeric:tabular-nums;text-align:right}
input[type=range]{-webkit-appearance:none;appearance:none;width:100%;height:34px;margin:2px 0 0;background:none;cursor:pointer;display:block}
input[type=range]::-webkit-slider-runnable-track{height:6px;border-radius:3px;background:linear-gradient(90deg,var(--ink) var(--q),var(--line) var(--q))}
input[type=range]::-moz-range-track{height:6px;border-radius:3px;background:linear-gradient(90deg,var(--ink) var(--q),var(--line) var(--q))}
input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:26px;height:26px;margin-top:-10px;border-radius:50%;background:#fff;border:1px solid rgb(0 0 0/.2);box-shadow:0 1px 4px rgb(0 0 0/.35)}
input[type=range]::-moz-range-thumb{width:24px;height:24px;border-radius:50%;background:#fff;border:1px solid rgb(0 0 0/.2);box-shadow:0 1px 4px rgb(0 0 0/.35)}
select,input[type=number]{min-height:44px;border-radius:12px;border:1px solid var(--line);padding:0 12px;background:color-mix(in srgb,var(--ink) 4%,var(--panel));color-scheme:light}select{width:100%}:host([dark]) :is(select,input){color-scheme:dark}option{background:var(--panel);color:var(--ink)}
label b{font-weight:500}.wide label b{display:block;margin-bottom:8px}
.scenario{display:grid;grid-template-columns:2.2fr 1fr 1fr 1fr 1fr;gap:12px;align-items:center;width:100%;text-align:left;padding:14px 10px;border-top:1px solid var(--line)}.note+.scenario{margin-top:12px}.scenario:hover,.scenario[aria-pressed=true]{background:var(--wash);border-radius:10px}.scenario b{display:block;font-weight:600;font-variant-numeric:tabular-nums}.scenario small{display:block;color:var(--dim);font-size:13.5px}
.empty{text-align:center;padding:48px 20px;color:var(--dim)}.empty .btn{margin-top:14px;color:var(--ink)}
:host([popup]) .page{padding-top:4px}
@container (max-width:760px){.two{grid-template-columns:minmax(0,1fr)}section{padding:16px 14px}.cols small{font-size:11.5px}.cols small.skip{visibility:hidden;width:0}.scenario{grid-template-columns:1fr 1fr}.scenario .name{grid-column:1/-1}.result{gap:8px 14px}}
@container (max-width:520px){.axis{display:none}.chart{grid-template-columns:minmax(0,1fr)}.detail{grid-template-columns:1fr 1fr}.head:has(.seg){flex-wrap:wrap}.head .seg{width:100%}.seg button{flex:1;padding:4px 6px}.result{grid-template-columns:1fr 1fr;gap:6px 14px}.big b{font-size:23px}.big span{font-size:12.5px}.cols small{font-size:10.5px}}
@media (max-width:600px){.page{padding:14px 10px 96px}}
`;

/*
 * Home Assistant replaces window.customElements with a scoped registry while it starts
 * (home-assistant/frontend#52960): define on the first registry and on any that follows.
 */
if (globalThis.window?.customElements) {
  const define = () => {
    for (const [tag, element] of [[CARD_TAG, EnergyBillsPvPlannerCard], [EDITOR_TAG, EnergyBillsPvPlannerCardEditor]]) {
      if (!window.customElements.get(tag)) window.customElements.define(tag, element);
    }
  };
  const first = window.customElements, again = () => { if (window.customElements !== first) define(); };
  define();
  first.whenDefined("home-assistant").then(again);
  for (const delay of [100, 500, 1000, 5000, 15000]) setTimeout(again, delay);

  window.customCards = window.customCards || [];
  if (!window.customCards.some((card) => card.type === CARD_TAG)) {
    const words = new Words({ language: document.documentElement.lang || navigator.language });
    window.customCards.push({ type: CARD_TAG, name: words.t("card_name"), description: words.t("card_description"), preview: true, documentationURL: "https://github.com/dnviti/ha-energy-bills/blob/main/docs/pv-planner.md" });
  }
}
