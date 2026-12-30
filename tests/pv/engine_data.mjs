/* Invented houses for the engine tests: smooth shapes, no real place or person. */

const MONTH_DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
export const MONTH_OF_DAY = MONTH_DAYS.flatMap((days, month) => Array(days).fill(month));
export const sum = (values) => values.reduce((a, b) => a + b, 0);
const normalize = (values) => { const total = sum(values); return values.map((v) => v / total); };

/* kWh of 1 kWp each month, after losses: a yearly wave for each direction. */
const wave = (mean, swing) => MONTH_DAYS.map((_, m) => mean - swing * Math.cos((2 * Math.PI * (m + 0.5)) / 12));
export const YIELDS = { south: wave(105, 45), west: wave(90, 50), east: wave(88, 48) };
const bell = (peak, width) => normalize(Array.from({ length: 24 }, (_, h) => Math.max(0, 1 - ((h - peak) / width) ** 2)));
export const SHAPES = { south: bell(12, 7), west: bell(14, 7), east: bell(10, 7) };
export const NIGHT = normalize([1, 1, 1, 1, 1, 0.5, ...Array(17).fill(0), 0.5]);
export const HOUSE = normalize([0.65, 0.6, 0.55, 0.52, 0.52, 0.55, 0.75, 0.85, 0.95, 1.05, 1.1, 1.15, 1.3, 1.2, 1.1, 1.1, 1.1, 1.15, 1.25, 1.35, 1.25, 1.1, 0.95, 0.8]);
const SKY = [0.3, 0.5, 0.9, 1.2, 1.5, 1.4, 1.2];

/* One entry a day: production of the 6 kWp on the roof, house and car consumption. */
export const DAYS = MONTH_OF_DAY.map((m, d) => {
  const inMonth = MONTH_OF_DAY.map((x, i) => (x === m ? SKY[i % 7] : 0));
  return { month: m, solar: (6 * YIELDS.south[m] * SKY[d % 7]) / sum(inMonth), house: 9 + 3 * Math.cos((2 * Math.PI * d) / 365) + (d % 5) * 0.4, car: d % 3 ? 5 : 0 };
});

const plane = (name) => ({
  source: "pvgis", database: "TEST", year: 2023,
  monthly: YIELDS[name],
  hourly: MONTH_OF_DAY.flatMap((m, d) => SHAPES[name].map((s) => (1000 * YIELDS[name][m] * s * DAYS[d].solar) / (6 * YIELDS.south[m]))),
});

export const SETTINGS = {
  electricity_price: 0.3, export_price: 0.08, annual_consumption: 3000, inverter_kw: 6, export_limit_kw: 0,
  fuel_unit: "m³", fuel_yearly: 0, fuel_price: 1, fuel_kwh_per_unit: 9, fuel_heating_share: 80,
  cost_per_kwp: 1000, cost_per_battery_kwh: 400, cost_per_heat_pump_kw: 600, fixed_cost: 0,
  tax_credit_percent: 50, tax_credit_years: 10, discount_rate: 0, horizon_years: 20, ev_kwh_per_100km: 18, car_fuel_per_100km: 0,
};

/* The house with 6 kWp to the south, a battery and a car. Losses are already in the yields. */
export const fullHouse = (settings = {}) => ({
  entry_id: "test", title: "Test", currency: "EUR", prices: [], missing: [],
  settings: { ...SETTINGS, ...settings },
  arrays: [{ id: "roof", name: "Roof", kwp: 6, tilt: 30, azimuth: 180, loss: 0 }],
  batteries: [{ id: "cellar", name: "Cellar", capacity: 11.52, power: 5.04, efficiency: 88.36 }],
  loads: [
    { id: "living", name: "Living room", heating_kw: 2, cooling_kw: 2.5, cost: 1500 },
    { id: "bed", name: "Bedroom", heating_kw: 1, cooling_kw: 1.5, cost: 900 },
  ],
  usage: {
    measured_days: 365,
    load: DAYS.flatMap((d) => HOUSE.map((s, h) => d.house * s + d.car * NIGHT[h])),
    ev: DAYS.flatMap((d) => NIGHT.map((s) => d.car * s)),
    solar: DAYS.flatMap((d) => SHAPES.south.map((s) => d.solar * s)),
  },
  reference: { tilt: 30, azimuth: 180 },
  planes: { "30/180": plane("south"), "30/270": plane("west"), "30/90": plane("east") },
  temperature: MONTH_OF_DAY.flatMap((_m, d) => Array.from({ length: 24 }, (_, h) => 14 - 11 * Math.cos((2 * Math.PI * (d - 20)) / 365) + 5 * Math.cos((2 * Math.PI * (h - 15)) / 24))),
});

/* A flat with no panels, no battery, no car, no history. */
export const emptyHouse = (settings = {}) => ({
  ...fullHouse({ inverter_kw: 0, ...settings }), arrays: [], batteries: [], loads: [],
  usage: { measured_days: 0, load: DAYS.flatMap(() => HOUSE.map((s) => 8 * s)), ev: null, solar: null },
});
