# Solar planner

The solar planner answers one question: what would change on your bills, and in how much you depend on the grid, if you added panels, a battery, heat pumps or an electric car? It works with or without panels already on the roof.

It is a card called **Solar planner** (`custom:energy-bills-pv-planner-card`). It follows the language, number format and currency of Home Assistant (English and Italian; English elsewhere).

![The solar planner card, with invented data](images/solar-planner-card.png)

## Set it up

Nothing is required. The more you describe, the closer the result.

1. **Consumption.** Set up the Energy dashboard of Home Assistant, or choose the meters in the integration options. The planner adds up grid, solar and battery; if the dashboard has a sensor for the consumption of the home, it uses that one.
2. **What you already have.** On the integration page add one *Solar panels* item for each group of panels with the same tilt and direction, and one *Home battery* item for each battery. Capacity is the usable one, without the reserve.
3. **Rooms, if you want.** Add a *Room for a heat pump* item for each room or zone, with its heating and cooling power and the price of the unit.
4. **Prices and costs.** Integration options, *Solar planner*. Every field may stay empty: energy prices then come from your bills. System costs start from round figures for EUR, USD, GBP and CHF. In any other currency they start at zero, like energy prices without bills, and the card asks for them.

In the card, start from an example and change it. Your plan is saved for your Home Assistant user, on every device. Prices changed in the card stay in your plan and do not touch the options; empty a price field to go back to the option.

## How it calculates

The card simulates one calendar year, hour by hour (8,760 hours; 29 February is left out). The simulation runs in the browser, so sliders answer at once. Home Assistant only provides data.

### Sunshine

Production comes from [PVGIS 5.3](https://re.jrc.ec.europa.eu/pvg_tools/en/), the free database of the EU Joint Research Centre. For each tilt and direction the integration asks two things: the long-term mean of each month, and the 8,760 hours of one recent real year. The hours are scaled so that each month adds up to its long-term mean. Shading from hills is included, shading from trees and buildings is not.

Answers are kept on disk for a year. PVGIS receives your location rounded to two decimals (about 1 km), the tilt and the direction, and nothing else.

| Situation | What happens |
|---|---|
| The regional database does not cover you | The worldwide ERA5 database is used |
| PVGIS does not answer | Data already saved are used. Without them, an estimate from the position of the sun is shown with a warning, and PVGIS is asked again after half an hour |
| PVGIS does not cover you, or you do not want to contact it | Enter twelve monthly yields in the options. PVGIS is then never contacted |

The estimate knows latitude, tilt and direction, but not your climate: expect errors of 25% or more. Your own yields are for 1 kWp facing the equator at 30°, before losses; other directions change in proportion.

### Panels you have and panels you plan

- If Home Assistant measures your solar production, those hours are used as they are. Days without measurements follow your description of the panels.
- Planned panels produce what PVGIS says for their direction, less 14% of losses. When you have measured production, it decides which days were sunny, so that old and new panels see the same weather. A shaded old roof does not lower the new panels.
- Panels you untick are removed from the measured production, in proportion to their expected yield.

### Consumption

The last 365 days of hourly statistics are used. Missing hours take the mean of the same hour in the same month. With less than 14 days of history the planner uses a typical household and the yearly consumption from the options (3,000 kWh unless you change it).

- **Electric car.** A new car uses its kilometres times the consumption in the options, spread evenly over the days. You choose how much is charged between 9 and 16; the rest is charged at night. If you gave the sensor of your charger, you can also move the charging of the car you have, day by day.
- **Heating and cooling.** Heating starts below 16 °C outdoors and cooling above 23 °C. A room reaches the power you entered in the coldest or warmest 1% of the hours, and needs proportionally less in between. Electricity is that heat divided by the seasonal efficiency (SCOP or SEER). Outdoor temperatures come from PVGIS.
- **Fuel saved.** The heat of the heat pumps replaces heating fuel, up to the part of your yearly fuel that heats the rooms. Hot water and cooking stay as they are.

### Battery, inverter and grid

In each hour the sun feeds the house first, then the battery, then the grid. The battery covers what is missing, and the grid the rest. All batteries act as one, with the sum of their capacity and power. The battery never charges from the grid. The efficiency of a full cycle is split equally between charging and discharging; new batteries have 90%, and a power that fills them in two hours unless you set one.

The inverter limit applies to panels and battery together. Panels can still charge the battery beyond it, as with a hybrid inverter. What fits nowhere is shown as *Lost*.

### Money

- **Yearly cost** = electricity bought + heating fuel − electricity sold − car fuel no longer bought. Fixed fees are left out, because a plan does not change them.
- **Investment** = panels per kWp + battery per kWh + heat pumps + a fixed amount for inverter and works. The tax credit is a percentage of all of it, paid in equal parts over the years you set.
- **Missing prices.** If anything in the plan has no price, including a chosen room, the card shows a dash instead of investment, payback and gain. Enter zero for a room that costs nothing.
- **Payback** is the moment when savings and tax credit have repaid the full investment. A tax credit paid over ten years therefore gives a longer payback than dividing the net investment by the savings.
- **Gain** is the total after the years in the options (20 by default). With a discount rate, future money counts less. Prices are kept constant.

## Limits

- One price for all hours. Time bands, hourly prices and charging the battery from the grid are not simulated.
- One hour is the smallest step, so short peaks are smoothed: real self-consumption is a little lower.
- Panels and batteries do not age, and maintenance, insurance and replacement are not counted.
- The efficiency of heat pumps does not change with the outdoor temperature. On very cold days they use more than shown.
- Consumption is last year's: a year that was unusual stays unusual.
- Taxes on electricity sold and local connection rules are not considered.

The result helps you to compare ideas. Ask an installer for a design and a quote before you spend money.

## When something looks wrong

| You see | Do this |
|---|---|
| "No consumption sensor" | Set up the Energy dashboard, or choose the grid sensor in the options |
| "A battery that is not described" | Add the *Home battery* item: without it today's figures count the battery as missing |
| "PVGIS does not answer now" | Nothing: it is asked again later. Its maintenance can last some days |
| "Some prices are not set" | Enter them in the card under *Costs*, or in the options |
| Fuel saved stays at zero | Enter the yearly heating fuel in the options |

## For developers

The simulation is the first half of `custom_components/energy_bills/www/pv-planner-card.js` and uses no browser API. Its tests run with `node --test tests/pv/engine.test.mjs`, and pytest runs them too when node is installed. They check that energy balances in every plan, that a plan without additions equals today, that the battery stays between empty and full, and that results agree with an independent implementation of the same model within 0.5% or 4 kWh. The data come from two websocket commands, `energy_bills/pv/data` and `energy_bills/pv/plane`.
