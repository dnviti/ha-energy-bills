/* Run with: node --test tests/pv/engine.test.mjs */
import assert from "node:assert/strict";
import { test } from "node:test";
import { buildModel, cleanPlan, emptyPlan, examples, finance, simulate } from "../../custom_components/energy_bills/www/pv-planner-card.js";
import { emptyHouse, fullHouse, sum } from "./engine_data.mjs";

const near = (actual, expected, tolerance = 1e-6) => assert.ok(Math.abs(actual - expected) <= tolerance, `${actual} is not ${expected} ± ${tolerance}`);
const plan = (patch) => ({ ...emptyPlan(), ...patch });
const WEST = { kwp: 4, tilt: 30, azimuth: 270 }, EAST = { kwp: 4, tilt: 30, azimuth: 90 };
const PLANS = {
  nothing: {},
  panels: { arrays: [WEST, EAST] },
  everything: { arrays: [WEST, EAST], batteryKwh: 12, inverterKw: 8, rooms: ["living", "bed"], coolingKw: 1, carKm: 12000, carMove: true, carSun: 70, extraKwhDay: 2 },
  replaced: { removed: ["roof"], arrays: [{ kwp: 9, tilt: 30, azimuth: 180 }], batteryKwh: 5, batteryKw: 1 },
  less: { extraKwhDay: -20 },
};

for (const [house, data] of [["full house", fullHouse({ fuel_yearly: 900 })], ["export limit", fullHouse({ export_limit_kw: 1.5 })], ["empty house", emptyHouse()]]) {
  const model = buildModel(data);
  for (const [name, patch] of Object.entries(PLANS)) {
    test(`energy balance closes: ${house}, ${name}`, () => {
      const { annual: a, months, battery: b } = simulate(model, plan(patch));
      near(a.production, a.direct + a.charge + a.gridExport + a.lost);
      near(a.load, a.direct + a.discharge + a.gridImport);
      near(a.load, a.house + a.car + a.climate);
      near(a.production, a.existing + a.planned);
      near(b.endLevel - b.startLevel, a.charge * b.eta - a.discharge / b.eta);
      assert.ok(b.lowest >= 0 && b.highest <= b.kwh + 1e-9, `battery between ${b.lowest} and ${b.highest} of ${b.kwh}`);
      for (const month of months) for (const value of [month.gridImport, month.gridExport, month.lost, month.direct]) assert.ok(value >= -1e-9);
    });
  }
}

test("a plan without additions is exactly today", () => {
  const model = buildModel(fullHouse({ fuel_yearly: 900 })), base = simulate(model, emptyPlan());
  assert.deepEqual(simulate(model, cleanPlan(JSON.parse(JSON.stringify(emptyPlan())))), base);
  const money = finance(model, emptyPlan(), base, base);
  assert.deepEqual([money.total, money.savings, money.payback, money.value], [0, 0, 0, 0]);
  /* Today follows the meters: nothing is rescaled. */
  near(base.annual.existing, sum(fullHouse().usage.solar));
  near(base.annual.load, sum(fullHouse().usage.load));
});

test("more panels, storage or use move the results the right way", () => {
  for (const data of [fullHouse(), emptyHouse()]) {
    const model = buildModel(data), run = (patch) => simulate(model, plan(patch));
    const ladder = (key, values, read) => values.map((v) => read(run(key(v))));
    const grows = (list, sign) => list.slice(1).forEach((v, i) => assert.ok(sign * (v - list[i]) >= -1e-6, `${list}`));
    const panels = (kwp) => ({ arrays: [{ ...WEST, kwp }] });
    grows(ladder(panels, [0, 1, 3, 6, 12], (r) => r.annual.gridImport), -1);
    grows(ladder(panels, [0, 1, 3, 6, 12], (r) => r.autonomy), 1);
    grows(ladder((batteryKwh) => ({ ...panels(6), batteryKwh }), [0, 2, 5, 10, 30], (r) => r.annual.gridImport), -1);
    grows(ladder((inverterKw) => ({ ...panels(12), inverterKw }), [2, 4, 8, 16], (r) => r.annual.lost), -1);
    grows(ladder((carKm) => ({ carKm }), [0, 5000, 20000], (r) => r.annual.gridImport), 1);
    grows(ladder((heatingUse) => ({ heatingKw: 4, heatingUse }), [0, 40, 100], (r) => r.annual.climate), 1);
  }
});

test("works with no panels, battery, car or history", () => {
  const model = buildModel(emptyHouse()), base = simulate(model, emptyPlan());
  assert.equal(base.autonomy, 0);
  assert.equal(base.kwp, 0);
  assert.equal(base.selfConsumption, 0);
  near(base.annual.gridImport, 8 * 365);
  assert.ok(base.months.every((m) => m.profiles.cloudy.days > 0 && m.profiles.sunny.days > 0));
  const sim = simulate(model, plan({ arrays: [{ kwp: 3, tilt: 30, azimuth: 180 }] }));
  near(sim.annual.production, 3 * 1260 * 0.86, 1);
  assert.ok(sim.autonomy > 20 && sim.autonomy < 60);
});

test("removed panels take their part of the measured production", () => {
  const data = fullHouse();
  data.arrays.push({ id: "shed", name: "Shed", kwp: 6, tilt: 30, azimuth: 180, loss: 0 });
  const model = buildModel(data);
  near(simulate(model, plan({ removed: ["shed"] })).annual.existing, simulate(model, emptyPlan()).annual.existing / 2);
  near(simulate(model, plan({ removed: ["shed", "roof"] })).annual.existing, 0);
});

test("days without measurements follow the described panels", () => {
  const data = fullHouse(), whole = simulate(buildModel(data), emptyPlan()).annual.existing;
  data.usage.solar = data.usage.solar.map((v, i) => (i < 200 * 24 ? null : v));
  near(simulate(buildModel(data), emptyPlan()).annual.existing, whole, 1);
});

test("planned panels yield what PVGIS says, on the days that were sunny", () => {
  const data = fullHouse();
  /* The old panels are half in the shade: that must not lower the new ones. */
  data.usage.solar = data.usage.solar.map((v) => v / 2);
  const sim = simulate(buildModel(data), plan({ arrays: [{ kwp: 1, tilt: 30, azimuth: 180 }] }));
  near(sim.annual.planned, 1260 * 0.86, 1);
});

test("heat pumps save no more fuel than heating burns", () => {
  const model = buildModel(fullHouse({ fuel_yearly: 900 })), some = simulate(model, plan({ rooms: ["bed"] })), huge = simulate(model, plan({ heatingKw: 100, scop: 4 }));
  assert.ok(some.fuelSaved > 0 && some.fuelSaved < 720);
  near(huge.fuelSaved, 720);
  near(huge.annual.climate, (720 * 9) / 4);
  near(huge.costs.fuel, 180);
  const unknown = simulate(buildModel(fullHouse()), plan({ rooms: ["bed"] }));
  assert.equal(unknown.fuelSaved, 0);
  assert.ok(unknown.annual.climate > 0);
});

test("a warm climate needs cooling and no heating", () => {
  const data = emptyHouse();
  data.temperature = data.temperature.map((v) => 27 + (v - 14) / 4);
  const model = buildModel(data);
  assert.equal(model.fullLoadHours.heating, 0);
  const sim = simulate(model, plan({ heatingKw: 5, coolingKw: 5 }));
  assert.ok(sim.annual.climate > 500 && Number.isFinite(sim.yearlyCost));
});

test("money: investment, tax credit, payback and discount", () => {
  const model = buildModel(fullHouse({ fixed_cost: 500 })), base = simulate(model, emptyPlan());
  const p = plan({ arrays: [WEST], batteryKwh: 5, rooms: ["bed"], heatingKw: 2, coolingKw: 3 }), sim = simulate(model, p), money = finance(model, p, base, sim);
  assert.deepEqual([money.panels, money.storage, money.works, money.climate], [4000, 2000, 500, 900 + 3 * 600]);
  near(money.credit, money.total / 2);
  near(money.savings, base.yearlyCost - sim.yearlyCost);
  /* A sum that can be checked by hand: 1000 invested, 100 saved and 50 of credit a year. */
  const hand = (settings) => finance({ settings: { ...model.settings, fixed_cost: 0, ...settings } }, emptyPlan(), { yearlyCost: 100 }, { yearlyCost: 0, addedKwp: 1, climateCost: 0 });
  near(hand({}).payback, 1000 / 150);
  near(hand({}).value, 100 * 20 + 500 - 1000);
  near(hand({ tax_credit_percent: 0 }).payback, 10);
  assert.ok(hand({ discount_rate: 5 }).payback > hand({}).payback);
  assert.ok(hand({ cost_per_kwp: 0 }).unpriced && !hand({}).unpriced);
  assert.equal(hand({ discount_rate: 20, tax_credit_percent: 0 }).payback, null);
});

test("a plan with an unknown price never looks free", () => {
  const noPrices = { cost_per_kwp: 0, cost_per_battery_kwh: 0, cost_per_heat_pump_kw: 0 };
  const run = (settings, patch, change = () => {}) => {
    const data = fullHouse({ fuel_yearly: 900, ...settings });
    change(data);
    const model = buildModel(data), p = plan(patch);
    return finance(model, p, simulate(model, emptyPlan()), simulate(model, p));
  };
  const noRoomPrice = (data) => { delete data.loads[1].cost; }, freeRoom = (data) => { data.loads[1].cost = 0; };
  for (const patch of [{ heatingKw: 3 }, { coolingKw: 3 }, { arrays: [WEST] }, { batteryKwh: 5 }]) {
    assert.ok(run(noPrices, patch).systemUnpriced, JSON.stringify(patch));
    assert.ok(!run({}, patch).unpriced, JSON.stringify(patch));
  }
  /* One missing price is enough, even when the rest of the plan has one. */
  assert.ok(run({}, { arrays: [WEST], rooms: ["living", "bed"] }, noRoomPrice).roomUnpriced);
  assert.ok(Number.isFinite(run({}, { rooms: ["bed"] }, noRoomPrice).total));
  assert.ok(!run({}, { rooms: ["living"] }, noRoomPrice).unpriced);
  /* A zero typed by the person is a price. */
  assert.ok(!run({}, { rooms: ["bed"] }, freeRoom).unpriced);
  assert.ok(!run(noPrices, {}).unpriced);
});

test("prices changed in the card apply to today as well", () => {
  const model = buildModel(fullHouse()), money = { electricity_price: 0.6 };
  near(simulate(model, emptyPlan(money)).costs.electricity, 2 * simulate(model, emptyPlan()).costs.electricity);
});

test("examples fit the house", () => {
  assert.deepEqual(examples(buildModel(emptyHouse()), { tilt: 30, azimuth: 180 }).map((x) => x.id), ["today", "panels", "battery", "large"]);
  assert.deepEqual(examples(buildModel(fullHouse()), { tilt: 30, azimuth: 180 }).map((x) => x.id), ["today", "car", "panels", "battery", "heating", "large"]);
  assert.ok(examples(buildModel(emptyHouse({ fuel_yearly: 800 })), { tilt: 30, azimuth: 180 }).find((x) => x.id === "heating").patch.heatingKw > 0);
});

test("a damaged saved plan is repaired", () => {
  assert.deepEqual(cleanPlan(undefined), emptyPlan());
  assert.deepEqual(cleanPlan("x"), emptyPlan());
  const cleaned = cleanPlan({ batteryKwh: "12", carKm: -5, scop: 0, arrays: [null, { kwp: 2 }, { kwp: 2, tilt: 30, azimuth: 180, evil: 1 }], rooms: [1, "a"], money: { electricity_price: null, export_price: 0.1 } });
  assert.deepEqual(cleaned, plan({ arrays: [{ kwp: 2, tilt: 30, azimuth: 180 }], rooms: ["a"], money: { export_price: 0.1 } }));
});

/* The same house in an independent implementation of the model (battery with a start charge
 * chosen by hand instead of a December before January, hence a few kWh of difference). */
const REFERENCE = [
  ["today", {}, { production: 7560.0, gridImport: 573.62, gridExport: 3062.39, discharge: 2152.2, savings: 0 }],
  ["panels", { arrays: [WEST, EAST], inverterKw: 10 }, { production: 16104.0, gridImport: 133.95, gridExport: 11186.48, discharge: 1996.49, savings: 781.83 }],
  ["battery", { arrays: [WEST, EAST], inverterKw: 10, batteryKwh: 11.52, batteryKw: 4.96 }, { production: 16104.0, gridImport: 10.81, gridExport: 11043.18, discharge: 2119.64, savings: 807.31 }],
  ["car", { carMove: true, carSun: 75 }, { production: 7560.0, gridImport: 472.64, gridExport: 3050.42, discharge: 1476.53, savings: 29.34 }],
];
for (const [name, patch, expected] of REFERENCE) {
  test(`agrees with an independent implementation: ${name}`, () => {
    const data = fullHouse();
    /* There the yields of new panels are already net of losses. */
    for (const key of ["30/90", "30/270"]) data.planes[key].hourly = data.planes[key].hourly.map((v) => v / 0.86);
    const model = buildModel(data), base = simulate(model, emptyPlan()), sim = simulate(model, plan(patch));
    const actual = { ...sim.annual, savings: base.yearlyCost - sim.yearlyCost };
    for (const [key, value] of Object.entries(expected)) near(actual[key], value, Math.max(4, value * 0.005));
  });
}
