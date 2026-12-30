<img src="custom_components/energy_bills/brand/icon.png" alt="" width="96">

# Energy Bills for Home Assistant

Upload your electricity and gas bills as PDF files. A language model reads them, and Home Assistant shows what you spend, what the next bill will be and which offer would cost less.

- **Any supplier, any country.** The model reads costs, use, taxes and dates from the text of the bill. Currency and country come from Home Assistant.
- **Estimates that follow your meters.** The next bill and the next 12 months combine your past bills with the meters of the Energy dashboard.
- **Offers compared on your real use.** Paste an offer, upload its PDF or type it. The yearly cost is computed, not guessed by a model.
- **A simulator.** One degree less at home, use moved to the cheap hours, a bigger battery: see what a year would cost.
- **A solar planner.** What more panels, a battery, a heat pump or an electric car would change. See [its page](docs/pv-planner.md).
- **Your choice of model.** A cloud service, your own server at home, or a model Home Assistant already uses.

Water, district heating, internet and waste bills are saved too, and added up separately.

![The Energy bills card, with invented data](docs/images/energy-bills-card.png)

> [!NOTE]
> Most of this code was written with the help of AI. It has automated tests with invented bills, but this version has not been tried yet with real bills and real models. The solar planner has not read real PVGIS data yet either: the service was closed for maintenance when this version was written. Models make mistakes: check the numbers of a bill before you rely on them.

## Install

You need Home Assistant 2026.12 or newer and [HACS](https://hacs.xyz).

1. [![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=dnviti&repository=ha-energy-bills&category=integration)
   Or add `https://github.com/dnviti/ha-energy-bills` in HACS as a custom repository of type *Integration*.
2. Download it and restart Home Assistant.
3. [![Add the integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=energy_bills)
   Or open **Settings → Devices & services → Add integration** and choose **Energy Bills**.

## Set it up

### 1. Who reads the bills

| Choice | What you need | Where the text of the PDFs goes |
|---|---|---|
| Mistral | An [API key](https://console.mistral.ai/api-keys) and an active subscription | To Mistral |
| Google Gemini | An [API key](https://aistudio.google.com/apikey) | To Google. With a free key, Google may use it to improve its products |
| OpenAI-compatible server | The address up to `/v1` and the name of the model, for example Ollama, LM Studio or llama.cpp | Only to that address |
| AI Task | An AI Task entity in Home Assistant | Wherever that entity sends it |

You can add a **backup**: it is asked once when the first choice fails, for example because the credit is used up. You can also skip the key and add it later. Until then you can type offers, but not read PDFs.

A local model must accept long texts (at least 32,000 tokens) and be good at producing JSON. Small models often misread bills.

### 2. Meters

The meters of the Energy dashboard are suggested. Leave a field empty to follow the Energy dashboard. Without meters, the estimates come only from the bills.

Choose the gas unit your bills are based on: m³ or kWh. Bills in another unit (therms, ccf, GJ and others) are converted, with the conversion printed on the bill when there is one.

### 3. Optional settings

Everything else is under **Configure**, and on the page of the integration:

- **Tariff and market prices.** Billing cycle, VAT, grid losses, network charges and levies, and sensors for the wholesale prices of electricity and gas. What you leave empty is taken from the bills. Units such as EUR/MWh or ct/kWh are converted; a sensor in another currency is not used.
- **Heating.** A thermostat and a *Schedule* helper: the simulator starts from their temperatures. It never changes the heating.
- **Appliances.** Which appliances of the Energy dashboard can run when it is convenient.
- **Add time-of-use band.** One for each band of your tariff, with its hours. Use the names printed on your bills. Leave the hours empty for the band of all the remaining time.
- **Add yearly fee.** A fixed amount collected with the bills, for example a broadcasting licence, and the months in which it is charged.
- **Add solar panels, battery, room.** For the [solar planner](docs/pv-planner.md).

To change the model or a key, choose **Reconfigure** in the menu of the integration. To follow more than one home, add the integration again.

### 4. The card

Edit a dashboard, press **Add card**, choose **By card** and look for **Energy bills**. A view of type *Panel* suits the full page best. In the card editor you can choose the home, a small summary instead of the full page, and sensors for the power of this moment.

Then open **Bills** in the card and drop your PDFs. A year of bills gives good estimates; two years also allow comparisons.

## What you get

**Sensors:** cost, electricity and gas of the last 12 months, average prices, latest bill, next bill (total, electricity and gas), forecast of the next 12 months, solar savings, other bills, number of bills, and the state of the reader.

**Buttons:** *Update forecast* and *Read all bills again*.

**Actions:**

| Action | What it does |
|---|---|
| `energy_bills.read_bill` | Reads a PDF that is already on the server, for example in `/media`. It can return the bill. If the bill is already saved it stops, unless you turn on *Replace* |
| `energy_bills.reread_bills` | Reads all the archived PDFs again, for example after choosing a better model |
| `energy_bills.update_forecast` | Reads meters and prices now |
| `energy_bills.delete_bill` | Deletes a bill and its PDF |

If you use the *Household Assistant* integration, its assistant can answer questions about your bills. Only users who may see the entities of the bills get an answer.

## How the numbers are computed

- **Next bill.** The use of the same months in the latest year with bills, day by day, or the average when a month has no bill yet. As the days go by, the meters count more.
- **Bills for the same days.** The card asks what a new bill is when a saved one covers the same days. A correction or a yearly settlement counts instead of the bills before it. Another meter is added up. If you have several meters, the card also asks which one is corrected. Bills with different supply codes belong to different meters without asking.
- **Prices.** The latest bill gives the price of one more kWh and the fixed costs. If that bill shows a market price, the estimate follows the market price sensor. It uses the average of the last 30 days, not the price of this moment. A new sensor needs a week of history; until then the card warns you.
- **Offers.** The price of the offer replaces the supplier's part of your present tariff. Network charges, levies, losses and VAT are added when the offer does not include them. If your bills do not show the supplier's part separately, it is guessed, and the card calls the result a rough estimate. To avoid that, enter the network charges and levies under **Configure → Tariff and market prices**. An offer that does not mention grid losses gets those of your bill, and is a rough estimate too.
- **Heating.** One degree changes the gas for heating by about 7%. The gas you also use in summer stays the same.

## Privacy

- PDFs, bills and offers stay in the configuration folder of Home Assistant (`.storage` and `energy_bills_pdfs`). They are part of your backups.
- To read a bill or an offer, its **full text** goes to the model you chose. The text of a bill usually contains your name, address and customer number. For it never to leave your home, choose a local server.
- The supply code printed on a bill is saved only as a short hash, to tell two meters apart.
- To compare offers, the model receives your yearly use, prices, solar production, main appliances and heating times: no names, addresses or bill numbers.
- Every key goes only to the address it was entered for. If you change the server, enter the key again. Plain http is allowed only for addresses in your home network. Keys are never logged or shown, and they are left out of the diagnostics.
- The solar planner asks [PVGIS](https://re.jrc.ec.europa.eu/pvg_tools/en/) for sunshine data with your location rounded to about 1 km.
- Administrators, and users who may see all the entities of the bills, can see the card. To add, change or delete something, a user must be allowed to control them. Normal users of Home Assistant are allowed to do both, read-only users can only look.

**Removing the integration deletes its bills, offers and PDFs.**

## If something does not work

| What you see | What to do |
|---|---|
| "The PDF has no text" | It is a scan or a photo. Download the original from the supplier's website |
| Wrong numbers in a bill | Open the bill in the card and read the PDF again, or try a better model. The card warns you when the parts of a bill do not add up to its total |
| "The bill is in …, but Home Assistant uses …" | Set the right currency in **Settings → System → General** |
| "A saved bill covers the same days" | Replace it if it is the same bill. Otherwise say whether the new one is a correction or settlement, or belongs to another meter |
| "The settings changed while this was running" | You saved a setting while a bill was being read. Nothing was lost: upload it again |
| No estimate for an offer | It follows the market: choose the market price sensor under **Configure → Tariff and market prices** |
| The bands are missing | Add them on the page of the integration, with the names printed on the bills |
| The card is not in the list | Reload the page and clear the cache of the browser. If you keep dashboards in YAML, the card is loaded on every page |
| A local model takes too long | It may take up to 15 minutes. Try a smaller model or a shorter bill |

To report a problem, download the diagnostics from the menu of the integration and open an [issue](https://github.com/dnviti/ha-energy-bills/issues). Suppliers, invoice numbers and keys are removed, amounts and use are not. Never attach a bill.

## Limits

- Scanned bills cannot be read.
- One currency for each Home Assistant. Bills in another currency are refused.
- Holidays count as normal days in the time-of-use bands, and bands follow whole hours.
- What you earn from energy sold to the grid is not part of the estimates.
- The estimate of the next bill covers electricity and gas together, even if you get separate bills.

## Development

```sh
uv venv --python 3.14
uv pip install -r requirements_test.txt --override requirements_test.txt
.venv/bin/ruff check .
.venv/bin/pytest
```

The tests of the solar planner also need Node.js.

## Licence

[MIT](LICENSE)
