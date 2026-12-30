/*
 * Dashboard card of Energy Bills: spending, forecasts, simulator, offers and bills.
 * No dependencies. Every number comes from the integration: nothing is computed twice.
 */

const CARD_TAG = "energy-bills-card";
const EDITOR_TAG = "energy-bills-card-editor";
const PLANNER_TAG = "energy-bills-pv-planner-card";
const DOMAIN = "energy_bills";

/* ==== Texts ==== */

const TEXT = {
  en: {
    title: "Energy costs", simulator: "Simulator", offers: "Offers", bills: "Bills", solar: "Solar planner", solar_short: "Solar",
    card_name: "Energy bills", card_description: "Bills, forecasts, simulator and offers.",
    loading: "Reading the bills.", retry: "Try again", close: "Close", reset: "Reset", cancel: "Cancel", remove: "Delete", open: "Open", configure: "Configure",
    err_load: "Cannot read the bills from Home Assistant.", err_view: "Cannot show this page: {detail}", err_server: "Home Assistant answered with error {status}.", err_none: "Home Assistant did not answer.",
    err_missing: "Energy Bills is not set up yet, or you may not see its entities.", err_planner: "The solar planner card is not loaded. Reload the page.", err_pdf: "Only PDF files can be added.",
    by_backup: "Answered by the backup model ({model}).",
    electricity: "Electricity", gas: "Gas", fees: "Fees and other", fee: "Fees", forecast: "Forecast", unchanged: "Without the changes",
    expected: "expected", billed: "billed", in_total: "in total", with_changes: "{amount} with the changes", than_year_ago: "{percent} on a year before",
    electricity_use: "electricity, {use}", gas_use: "gas, {use}",
    expired: "The conditions of your tariff expired on {date}.", expiring: "The conditions of your tariff expire on {date}.", save_with: "With {offer} you would spend about {amount} less in a year, at today's prices.", compare_offers: "Compare offers",
    no_reader: "The reader of the bills is not set up: until then PDFs cannot be read.",
    first_bill: "Add your first PDF bill: charts, estimates and comparisons start from there.", add_a_bill: "Add a bill", only_other: "There are only other bills so far. Add one for electricity or gas to see estimates.",
    last_bill: "Latest bill {amount}, {period}.", last_bill_due: "Latest bill {amount}, due on {date}.",
    next_bill: "Next bill, estimate", day_of: "Day {day} of {total}.", year_before: "{percent} on a year before ({amount}).", recalculate: "Update", recalculating: "Updating", recalculated: "Estimate updated.", on_bill: "on the bill",
    one_year: "A year of energy", last_months_one: "last month, {amount} a month", last_months_other: "last {n} months, {amount} a month", next_12: "Next 12 months", next_12_help: "With today's tariff and use.",
    price_electricity: "Average price of electricity", price_gas: "Average price of gas", price_help: "All included, last 12 months.", other_services: "Other bills", other_services_help: "Water, internet and the like, last 12 months.",
    spending: "Spending over time", by_bill: "Bills", by_month: "Months", by_year: "Year on year", spending_view: "Spending view", month: "month", yoy_empty: "At least two bills for the same period in different years are needed.",
    now: "Now", from_sun: "From the sun", home_uses: "Home uses", battery: "Battery", market_price: "Market price of electricity", market_help: "Wholesale, before charges and taxes.", band_prices: "Your price, taxes included.", now_band: "{band}, now", now_empty: "Choose a market price sensor in the settings of the integration, or live sensors in the settings of this card.",
    other_hours: "All other hours", every_day: "Every day",
    solar_year_one: "Solar, last month", solar_year_other: "Solar, last {n} months", solar_none: "No solar production in the Energy dashboard.", worth_more: "Is more worth it?", saved: "saved, estimate", used_home: "Used at home", used_home_help: "{percent} of what was produced ({total}).", sold: "Sold to the grid", sold_help: "Energy you could use or store.", bought: "Taken from the grid", bought_help: "The sun covers {percent} of your use.", through_battery: "Through the battery", through_battery_help: "It gives back {percent}.",
    usage: "Use and prices", prices: "Prices", usage_view: "Use view", electricity_per: "Electricity, {unit}", gas_per: "Gas, {unit}", usage_electricity: "{period}: {use}.", usage_band: "{period}: {use}, of which {percent} in {band}.", usage_gas: "{period}: {use} of gas.", usage_prices: "{period}: {list}.",
    loads: "What uses electricity, last 12 months", loads_empty: "No appliances in the Energy dashboard.", shiftable: "can run when it is convenient", per_100: "Every 100 kWh from the grid cost about {amount}.",
    day: "A typical day", day_help: "Where electricity comes from, hour by hour.", grid: "Grid", sun: "Sun", at_hour: "{hour}", band_weekday: "{band} on Mondays", from_grid: "from the grid", from_battery: "from the battery", sun_part: "from the sun", sun_sold: "from the sun, {use} sold",
    need_bills: "Add some bills to use the simulator.", next_year: "in the next 12 months", as_now: "As now", per_year: "a year, {percent}", move_slider: "move a slider to see what changes", examples: "Examples",
    p_cooler: "{degrees} less at home", p_shift: "30% of {from} moved to {to}", p_solar: "{use} more while the sun shines", p_battery: "More battery",
    heating: "Heating", temperature: "Temperature at home", temperature_now: "Average today {value}.", temperature_help: "Compared with today.", gas_saved: "You save {use} of gas.", gas_saving: "Other gas savings", gas_saving_help: "For example another heat source, or less hot water.",
    slots: "Change the single periods", slots_help: "They start from your schedule. This is only a trial: the heating does not change.", slot_start: "Start of period {n}", less: "Lower", more: "Higher", slot_remove: "Remove", slot_add: "Add period", slot_reset: "Back to your schedule",
    when: "When you use electricity", shift: "Use moved to {to}", shift_help: "From {from}, the dearest band, to the cheapest.", to_sun: "Use moved to sunny hours", to_sun_help: "Car, washing machine. Today you sell {use} a year.", per_year_unit: "{value} a year",
    system: "System and use", production: "Solar production", production_help: "For a full study open the solar planner.", capture: "Sold energy that goes into a battery", capture_help: "With a bigger battery.", extra: "More or less use", extra_help: "For example a car or a heat pump.", per_month: "{value} a month",
    tariff_section: "Prices and tariff", tariff: "Tariff", tariff_try: "Try one of the saved offers.", tariff_none: "Add an offer to try it here.", yours_now: "Yours, as it is now", wholesale_electricity: "Wholesale price of electricity", wholesale_gas: "Wholesale price of gas", wholesale_help: "Matters only for tariffs that follow the market.", baseline: "Compared with {amount} in the next 12 months, with today's tariff and use.",
    fixed: "fixed {price}", indexed: "market plus {price}", bands_n: "{n} bands", all_in: "all included", offers_with_changes: "The comparison includes the changes made in the simulator.", comparison: "Compared on your use", your_tariff: "Your tariff", current: "Current", a_year: "a year", advised: "Recommended by {name}", months: "{n} months", more_money: "{amount} more", less_money: "{amount} less", try_it: "Try in the simulator", yes_delete: "Yes, delete",
    no_offers: "No saved offers. Add one below.", offers_note: "Estimate over 12 months with charges and taxes. Always check the terms of the offer before you sign.",
    market_price_missing: "It follows the market, but the electricity market price is not known: choose a sensor in the settings of the integration.", gas_market_price_missing: "It follows the market, but the gas market price is not known: choose a sensor in the settings of the integration.", offer_for_a_service_not_used: "It is for a service that is not on your bills.", unknown_gas_unit: "Its gas unit is not known.",
    add_offer: "Add an offer", how_to_add: "How to add it", as_text: "Text", as_pdf: "PDF", by_hand: "By hand", paste: "Paste the text here: prices, fixed fees, duration", offer_text: "Text of the offer", read_offer: "Read the offer", reading: "Reading", offer_pdf_help: "The document with the economic terms: prices and fees are read from it.", choose_pdf: "Choose the PDF", offer_added: "{name}: added to the comparison.", offer_short: "Paste the text of the offer, with its prices.", offer_deleted: "Offer deleted.",
    supplier: "Supplier", offer_name: "Name of the offer", supply: "Supply", both: "Electricity and gas", only_electricity: "Electricity only", only_gas: "Gas only", duration: "Duration, months", type_electricity: "Price of electricity", type_gas: "Price of gas", type_fixed: "Fixed", type_indexed: "Market price plus a spread", price_or_spread: "Price or spread, {unit}", monthly_fee_electricity: "Fixed fee electricity, {unit} a month", monthly_fee_gas: "Fixed fee gas, {unit} a month", losses: "Grid losses added to the price, % (empty if not mentioned)", tax_included: "Prices include taxes", network_included: "Prices include network charges and levies", save_offer: "Save and compare", saving: "Saving",
    opinion: "An opinion on the offers", opinion_help: "{name} compares the saved offers with your home and points out risks and advantages.", wish: "What matters to you? For example: a price fixed for 24 months", ask: "Ask for an opinion", comparing: "Comparing", opinion_ready: "The opinion is ready.", risk_low: "low risk", risk_medium: "medium risk", risk_high: "high risk", pros: "In favour.", cons: "Against.", tips: "What to do.",
    drop: "Drop the PDFs here or choose them. {name} reads amounts, use and dates.", choose_pdfs: "Choose the PDFs", bills_count_one: "1 bill", bills_count_other: "{n} bills", reread_all: "Read all PDFs again", yes_reread_one: "Yes, read 1 PDF again", yes_reread_other: "Yes, read {n} PDFs again", no_bills: "No bills: add the first one.", due_on: "due on {date}",
    bill_added_one: "Bill read and added.", bill_added_other: "{n} bills read and added.", bill_failed: "{ok} added, {bad} not read: {error}", bills_reread_one: "1 bill read again.", bills_reread_other: "{n} bills read again.", bill_deleted: "Bill deleted.",
    period: "Period", invoice: "Invoice", issued: "Issued", due: "Due", offer: "Offer", until: "{offer}, until {date}", price_all_in: "Price, all included", price_energy: "Price of the energy", market_average: "Average market price", fixed_costs: "Fixed charges", taxes: "Taxes", estimated: "Estimated use", printed: "Printed on the bill", difference: "The parts of this bill differ from its total by {amount}: check it against the PDF.", reread: "Read the PDF again", yes_delete_bill: "Yes, delete the bill",
    water: "Water", district_heating: "District heating", internet: "Internet", waste: "Waste", other: "Other",
    save_maybe: "{offer} may cost you less: see the comparison.", rough: "Rough estimate: your bills do not show the network charges and levies apart, or the offer does not mention grid losses. You can enter the network charges under Configure, Tariff and market prices.", rough_short: "rough estimate",
    price_now_note: "There are not yet enough days of market prices: the price of this moment is used for the whole year, so these figures can change a lot.", market_average_30: "Average of the last 30 days, used for the estimates: {price}.", price_unreadable: "The unit of {entity} cannot be read as a price in {currency}: choose another sensor.",
    reading_n: "Reading {n} of {total}", already_bill_one: "{period}, {supplier}, {amount}: a saved bill covers the same days ({old}).", already_bill_other: "{period}, {supplier}, {amount}: {n} saved bills cover the same days.", other_meter: "Another meter", which_meter: "Which meter is it for?", keep_correction: "Correction or settlement", not_counted: "not counted: a later bill covers these days", already_offer: "There is already an offer called {name}.", replace: "Replace it", keep_both: "Keep both", discard: "Discard", decide_one: "1 may already be there: decide what to do.", decide_other: "{n} may already be there: decide what to do.", replaced: "Replaced.", kept: "Both are saved.", discarded: "Discarded.",
    next_short: "next bill, {period}", last_short_one: "last month", last_short_other: "last {n} months", compact_line: "Day {day} of {total}.",
    e_entry: "Home", e_mode: "Layout", e_full: "Full page", e_compact: "Summary", e_path: "Page opened by the summary", e_solar: "Solar power now", e_house: "Power used now", e_battery: "Battery charge now",
  },
  it: {
    title: "Spese energia", simulator: "Simulatore", offers: "Offerte", bills: "Bollette", solar: "Studio fotovoltaico", solar_short: "Fotovoltaico",
    card_name: "Bollette", card_description: "Bollette, previsioni, simulatore e offerte.",
    loading: "Leggo le bollette.", retry: "Riprova", close: "Chiudi", reset: "Azzera", cancel: "Annulla", remove: "Elimina", open: "Apri", configure: "Configura",
    err_load: "Non riesco a leggere le bollette da Home Assistant.", err_view: "Non riesco a mostrare questa pagina: {detail}", err_server: "Home Assistant ha risposto con l'errore {status}.", err_none: "Home Assistant non ha risposto.",
    err_missing: "Energy Bills non è ancora configurato, o non puoi vedere le sue entità.", err_planner: "La card dello studio fotovoltaico non è caricata. Ricarica la pagina.", err_pdf: "Servono file PDF.",
    by_backup: "Risposta data dal modello di riserva ({model}).",
    electricity: "Luce", gas: "Gas", fees: "Quote e altro", fee: "Quote", forecast: "Previste", unchanged: "Senza le modifiche",
    expected: "prevista", billed: "emessa", in_total: "in totale", with_changes: "{amount} con le modifiche", than_year_ago: "{percent} su un anno prima",
    electricity_use: "luce, {use}", gas_use: "gas, {use}",
    expired: "Le condizioni della tua tariffa sono scadute il {date}.", expiring: "Le condizioni della tua tariffa scadono il {date}.", save_with: "Con {offer} spenderesti circa {amount} in meno all'anno, ai prezzi di oggi.", compare_offers: "Confronta le offerte",
    no_reader: "Il lettore delle bollette non è configurato: per ora non posso leggere i PDF.",
    first_bill: "Aggiungi la prima bolletta in PDF: da lì nascono grafici, stime e confronti.", add_a_bill: "Aggiungi una bolletta", only_other: "Per ora ci sono solo altre bollette. Aggiungine una di luce o gas per vedere le stime.",
    last_bill: "Ultima bolletta {amount}, {period}.", last_bill_due: "Ultima bolletta {amount}, scade il {date}.",
    next_bill: "Prossima bolletta, stima", day_of: "Giorno {day} di {total}.", year_before: "{percent} su un anno prima ({amount}).", recalculate: "Ricalcola", recalculating: "Ricalcolo in corso", recalculated: "Stima aggiornata.", on_bill: "in bolletta",
    one_year: "Un anno di energia", last_months_one: "ultimo mese, {amount} al mese", last_months_other: "ultimi {n} mesi, {amount} al mese", next_12: "Prossimi 12 mesi", next_12_help: "Con la tariffa e i consumi di oggi.",
    price_electricity: "Prezzo medio della luce", price_gas: "Prezzo medio del gas", price_help: "Tutto compreso, ultimi 12 mesi.", other_services: "Altre bollette", other_services_help: "Acqua, internet e simili, ultimi 12 mesi.",
    spending: "Spesa nel tempo", by_bill: "Bollette", by_month: "Mesi", by_year: "Anno su anno", spending_view: "Vista della spesa", month: "mese", yoy_empty: "Servono almeno due bollette dello stesso periodo in anni diversi.",
    now: "Adesso", from_sun: "Dal sole", home_uses: "Usa la casa", battery: "Batteria", market_price: "Prezzo all'ingrosso della luce", market_help: "Senza oneri e imposte.", band_prices: "Il tuo prezzo, imposte comprese.", now_band: "{band}, ora", now_empty: "Scegli un sensore del prezzo di mercato nelle impostazioni dell'integrazione, o i sensori in tempo reale in quelle di questa card.",
    other_hours: "Tutte le altre ore", every_day: "Tutti i giorni",
    solar_year_one: "Fotovoltaico, ultimo mese", solar_year_other: "Fotovoltaico, {n} mesi", solar_none: "Nessuna produzione fotovoltaica nel pannello Energia.", worth_more: "Ampliarlo conviene?", saved: "risparmiati, stima", used_home: "Usati in casa", used_home_help: "{percent} di quello prodotto ({total}).", sold: "Ceduti alla rete", sold_help: "Energia che si potrebbe usare o accumulare.", bought: "Presi dalla rete", bought_help: "Il sole copre il {percent} dei consumi.", through_battery: "Passati dalla batteria", through_battery_help: "Ne restituisce il {percent}.",
    usage: "Consumi e prezzi", prices: "Prezzi", usage_view: "Vista dei consumi", electricity_per: "Luce, {unit}", gas_per: "Gas, {unit}", usage_electricity: "{period}: {use}.", usage_band: "{period}: {use}, di cui {percent} in {band}.", usage_gas: "{period}: {use} di gas.", usage_prices: "{period}: {list}.",
    loads: "Chi consuma la luce, 12 mesi", loads_empty: "Nessun elettrodomestico nel pannello Energia.", shiftable: "si può usare quando conviene", per_100: "Ogni 100 kWh presi dalla rete costano circa {amount}.",
    day: "Una giornata tipo", day_help: "Da dove arriva la luce, ora per ora.", grid: "Rete", sun: "Sole", at_hour: "ore {hour}", band_weekday: "{band} il lunedì", from_grid: "dalla rete", from_battery: "dalla batteria", sun_part: "dal sole", sun_sold: "dal sole, {use} ceduti",
    need_bills: "Carica qualche bolletta per usare il simulatore.", next_year: "nei prossimi 12 mesi", as_now: "Come ora", per_year: "all'anno, {percent}", move_slider: "muovi un cursore per vedere cosa cambia", examples: "Esempi",
    p_cooler: "{degrees} in meno in casa", p_shift: "30% di {from} spostato in {to}", p_solar: "{use} in più nelle ore di sole", p_battery: "Più batteria",
    heating: "Riscaldamento", temperature: "Temperatura in casa", temperature_now: "Media di oggi {value}.", temperature_help: "Rispetto a oggi.", gas_saved: "Risparmi {use} di gas.", gas_saving: "Altro risparmio di gas", gas_saving_help: "Per esempio un'altra fonte di calore, o meno acqua calda.",
    slots: "Cambia le singole fasce", slots_help: "Parti dal tuo programma. Qui è solo una prova: il riscaldamento non cambia.", slot_start: "Inizio fascia {n}", less: "Più bassa", more: "Più alta", slot_remove: "Togli", slot_add: "Aggiungi fascia", slot_reset: "Torna al tuo programma",
    when: "Quando usi la luce", shift: "Consumi spostati in {to}", shift_help: "Da {from}, la fascia più cara, alla più economica.", to_sun: "Consumi spostati nelle ore di sole", to_sun_help: "Auto, lavatrice. Oggi cedi {use} all'anno.", per_year_unit: "{value} all'anno",
    system: "Impianto e consumi", production: "Produzione del fotovoltaico", production_help: "Per uno studio completo apri lo studio fotovoltaico.", capture: "Energia ceduta che finisce in batteria", capture_help: "Con una batteria più grande.", extra: "Consumi in più o in meno", extra_help: "Per esempio un'auto o una pompa di calore.", per_month: "{value} al mese",
    tariff_section: "Prezzi e tariffa", tariff: "Tariffa", tariff_try: "Prova una delle offerte salvate.", tariff_none: "Aggiungi un'offerta per provarla qui.", yours_now: "La tua, com'è ora", wholesale_electricity: "Prezzo della luce all'ingrosso", wholesale_gas: "Prezzo del gas all'ingrosso", wholesale_help: "Conta solo per le tariffe che seguono il mercato.", baseline: "Base di confronto: {amount} nei prossimi 12 mesi, con la tariffa e i consumi di oggi.",
    fixed: "fissa {price}", indexed: "mercato più {price}", bands_n: "{n} fasce", all_in: "tutto compreso", offers_with_changes: "Il confronto tiene conto delle modifiche fatte nel simulatore.", comparison: "Confronto sui tuoi consumi", your_tariff: "La tua tariffa", current: "Attuale", a_year: "all'anno", advised: "Consigliata da {name}", months: "{n} mesi", more_money: "{amount} in più", less_money: "{amount} in meno", try_it: "Prova nel simulatore", yes_delete: "Sì, elimina",
    no_offers: "Nessuna offerta salvata. Aggiungine una qui sotto.", offers_note: "Stima su 12 mesi con oneri e imposte. Controlla sempre la scheda dell'offerta prima di firmare.",
    market_price_missing: "Segue il mercato, ma il prezzo di mercato della luce non è noto: scegli un sensore nelle impostazioni dell'integrazione.", gas_market_price_missing: "Segue il mercato, ma il prezzo di mercato del gas non è noto: scegli un sensore nelle impostazioni dell'integrazione.", offer_for_a_service_not_used: "Riguarda un servizio che non è nelle tue bollette.", unknown_gas_unit: "La sua unità del gas non è nota.",
    add_offer: "Aggiungi un'offerta", how_to_add: "Come aggiungerla", as_text: "Testo", as_pdf: "PDF", by_hand: "A mano", paste: "Incolla qui il testo: prezzi, quote fisse, durata", offer_text: "Testo dell'offerta", read_offer: "Leggi l'offerta", reading: "Lettura in corso", offer_pdf_help: "Il documento con le condizioni economiche: prezzi e quote vengono letti da lì.", choose_pdf: "Scegli il PDF", offer_added: "{name}: aggiunta al confronto.", offer_short: "Incolla il testo dell'offerta, con i prezzi.", offer_deleted: "Offerta eliminata.",
    supplier: "Fornitore", offer_name: "Nome dell'offerta", supply: "Fornitura", both: "Luce e gas", only_electricity: "Solo luce", only_gas: "Solo gas", duration: "Durata, mesi", type_electricity: "Prezzo della luce", type_gas: "Prezzo del gas", type_fixed: "Fisso", type_indexed: "Prezzo di mercato più uno spread", price_or_spread: "Prezzo o spread, {unit}", monthly_fee_electricity: "Quota fissa luce, {unit} al mese", monthly_fee_gas: "Quota fissa gas, {unit} al mese", losses: "Perdite di rete aggiunte al prezzo, % (vuoto se non indicate)", tax_included: "Prezzi con imposte comprese", network_included: "Prezzi con trasporto e oneri compresi", save_offer: "Salva e confronta", saving: "Salvataggio in corso",
    opinion: "Parere sulle offerte", opinion_help: "{name} confronta le offerte salvate con la tua casa e segnala rischi e vantaggi.", wish: "Cosa ti interessa? Per esempio: prezzo bloccato per 24 mesi", ask: "Chiedi un parere", comparing: "Confronto in corso", opinion_ready: "Parere pronto.", risk_low: "rischio basso", risk_medium: "rischio medio", risk_high: "rischio alto", pros: "A favore.", cons: "Contro.", tips: "Cosa fare.",
    drop: "Trascina qui i PDF o sceglili. {name} legge importi, consumi e scadenze.", choose_pdfs: "Scegli i PDF", bills_count_one: "1 bolletta", bills_count_other: "{n} bollette", reread_all: "Rileggi tutti i PDF", yes_reread_one: "Sì, rileggi 1 PDF", yes_reread_other: "Sì, rileggi {n} PDF", no_bills: "Nessuna bolletta: aggiungi la prima.", due_on: "scade il {date}",
    bill_added_one: "Bolletta letta e aggiunta.", bill_added_other: "{n} bollette lette e aggiunte.", bill_failed: "{ok} aggiunte, {bad} non lette: {error}", bills_reread_one: "1 bolletta riletta.", bills_reread_other: "{n} bollette rilette.", bill_deleted: "Bolletta eliminata.",
    period: "Periodo", invoice: "Fattura", issued: "Emessa", due: "Scadenza", offer: "Offerta", until: "{offer}, fino al {date}", price_all_in: "Prezzo tutto compreso", price_energy: "Prezzo dell'energia", market_average: "Prezzo medio di mercato", fixed_costs: "Quote fisse", taxes: "Imposte", estimated: "Consumo stimato", printed: "Scritto in bolletta", difference: "Le parti di questa bolletta differiscono dal totale di {amount}: confrontala con il PDF.", reread: "Rileggi il PDF", yes_delete_bill: "Sì, elimina la bolletta",
    water: "Acqua", district_heating: "Teleriscaldamento", internet: "Internet", waste: "Rifiuti", other: "Altro",
    save_maybe: "{offer} potrebbe costarti meno: guarda il confronto.", rough: "Stima approssimativa: le tue bollette non mostrano a parte trasporto e oneri, o l'offerta non indica le perdite di rete. Trasporto e oneri si possono inserire in Configura, Tariffa e prezzi di mercato.", rough_short: "stima approssimativa",
    price_now_note: "Non ci sono ancora abbastanza giorni di prezzi di mercato: per tutto l'anno si usa il prezzo di questo momento, quindi queste cifre possono cambiare molto.", market_average_30: "Media degli ultimi 30 giorni, usata per le stime: {price}.", price_unreadable: "L'unità di {entity} non si può leggere come prezzo in {currency}: scegli un altro sensore.",
    reading_n: "Lettura {n} di {total}", already_bill_one: "{period}, {supplier}, {amount}: una bolletta salvata copre gli stessi giorni ({old}).", already_bill_other: "{period}, {supplier}, {amount}: {n} bollette salvate coprono gli stessi giorni.", other_meter: "Altro contatore", which_meter: "Di quale contatore è?", keep_correction: "Rettifica o conguaglio", not_counted: "non conteggiata: una bolletta successiva copre questi giorni", already_offer: "C'è già un'offerta che si chiama {name}.", replace: "Sostituiscila", keep_both: "Tieni entrambe", discard: "Scarta", decide_one: "1 potrebbe essere già presente: scegli cosa fare.", decide_other: "{n} potrebbero essere già presenti: scegli cosa fare.", replaced: "Sostituita.", kept: "Sono salvate entrambe.", discarded: "Scartata.",
    next_short: "prossima bolletta, {period}", last_short_one: "ultimo mese", last_short_other: "ultimi {n} mesi", compact_line: "Giorno {day} di {total}.",
    e_entry: "Casa", e_mode: "Aspetto", e_full: "Pagina intera", e_compact: "Riassunto", e_path: "Pagina aperta dal riassunto", e_solar: "Potenza solare adesso", e_house: "Potenza usata adesso", e_battery: "Carica della batteria adesso",
  },
};

const NUMBER_LOCALES = { comma_decimal: "en-US", decimal_comma: "de", space_comma: "fr", quote_decimal: "de-CH" };
const parseDay = (iso) => (iso ? new Date(`${iso}T12:00:00`) : null);
/* A real minus sign, as wide as the plus. */
const minus = (text) => text.replace("-", "−");
const known = (v) => v !== null && v !== undefined && Number.isFinite(Number(v));

/* Texts, numbers, money and dates in the person's language and number format. */
class Words {
  constructor(hass, currency) {
    this.language = hass?.locale?.language || hass?.language || "en";
    this.texts = TEXT[this.language.split("-")[0]] || TEXT.en;
    const format = hass?.locale?.number_format;
    this.locale = NUMBER_LOCALES[format] || (format === "system" ? undefined : this.language);
    this.grouping = format === "none" ? false : "always";
    this.currency = currency || hass?.config?.currency || "EUR";
    this.fahrenheit = hass?.config?.unit_system?.temperature === "°F";
  }
  t(key, values = {}) { return (this.texts[key] ?? TEXT.en[key] ?? key).replace(/\{(\w+)\}/g, (_, name) => values[name] ?? ""); }
  plural(key, n, values = {}) { return this.t(`${key}_${n === 1 ? "one" : "other"}`, { n, ...values }); }
  number(v, digits = 0, unit = "") {
    if (!known(v)) return "–";
    const text = minus(new Intl.NumberFormat(this.locale, { minimumFractionDigits: digits, maximumFractionDigits: digits, useGrouping: this.grouping }).format(Number(v)));
    return unit ? `${text}\u00A0${unit}` : text;
  }
  money(v, whole = false, sign = "auto") {
    if (!known(v)) return "–";
    return minus(new Intl.NumberFormat(this.locale, { style: "currency", currency: this.currency, useGrouping: this.grouping, signDisplay: sign, ...(whole ? { minimumFractionDigits: 0, maximumFractionDigits: 0 } : {}) }).format(Number(v)));
  }
  get symbol() { return new Intl.NumberFormat(this.locale, { style: "currency", currency: this.currency }).formatToParts(1).find((p) => p.type === "currency").value; }
  price(v, unit) {
    if (!known(v)) return "–";
    const size = Math.abs(v), text = new Intl.NumberFormat(this.locale, { minimumFractionDigits: size >= 10 ? 1 : 3, maximumFractionDigits: size >= 10 ? 2 : 4 }).format(Number(v));
    return `${text}\u00A0${this.symbol}/${unit}`;
  }
  percent(v, digits = 0, sign = "auto") { return known(v) ? minus(new Intl.NumberFormat(this.locale, { style: "percent", minimumFractionDigits: digits, maximumFractionDigits: digits, signDisplay: sign }).format(v / 100)) : "–"; }
  date(iso, month = "long") { const d = parseDay(iso); return d ? new Intl.DateTimeFormat(this.language, { day: "numeric", month, year: "numeric" }).format(d) : "–"; }
  months(start, end) {
    if (!start) return "–";
    return new Intl.DateTimeFormat(this.language, { month: "short", year: "numeric" }).formatRange(parseDay(start), parseDay(end || start));
  }
  season(start, end) { return new Intl.DateTimeFormat(this.language, { month: "long" }).formatRange(parseDay(start), parseDay(end)); }
  /* Under the columns: first month and year, on two lines. */
  tick(iso) { const d = parseDay(iso); return `${new Intl.DateTimeFormat(this.language, { month: "short" }).format(d).replace(".", "")}\n${String(d.getFullYear()).slice(2)}`; }
  weekday(name) { return new Intl.DateTimeFormat(this.language, { weekday: "short" }).format(new Date(2024, 0, 1 + WEEKDAYS.indexOf(name))); }
  degrees(celsius, difference = false) {
    if (!known(celsius)) return "–";
    const v = this.fahrenheit ? celsius * 1.8 + (difference ? 0 : 32) : Number(celsius);
    return `${this.number(Math.round(v * 10) / 10, this.fahrenheit ? 0 : 1)}°`;
  }
}

const WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];

/* ==== Drawing helpers ==== */

const esc = (value) => (value === null || value === undefined ? "" : String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;"));

function navigate(path) {
  history.pushState(null, "", path);
  window.dispatchEvent(new CustomEvent("location-changed", { bubbles: true, composed: true }));
}

/* Change the DOM without building it again: focus, dragged sliders and half-typed text stay. */
function morph(a, b) {
  if (a.nodeType !== b.nodeType || a.nodeName !== b.nodeName) return a.replaceWith(b);
  if (a.nodeType === 3) { if (a.data !== b.data) a.data = b.data; return; }
  if (a.nodeType !== 1) return;
  for (const { name } of [...a.attributes]) if (!b.hasAttribute(name) && name !== "open") a.removeAttribute(name);
  for (const { name, value } of [...b.attributes]) if (a.getAttribute(name) !== value) a.setAttribute(name, value);
  if (a.nodeName === "INPUT" && a.type === "range" && a.value !== b.getAttribute("value")) a.value = b.getAttribute("value");
  if (a.nodeName === "INPUT" && a.type === "time" && a.getRootNode().activeElement !== a) a.value = b.getAttribute("value");
  if (a.nodeName === "TEXTAREA") return;
  const x = [...a.childNodes], y = [...b.childNodes];
  y.forEach((n, i) => (x[i] ? morph(x[i], n) : a.appendChild(n)));
  x.slice(y.length).forEach((n) => n.remove());
  if (a.nodeName === "SELECT" && a.dataset.sync !== undefined) a.value = b.value;
}

const ICONS = {
  simulator: '<path d="M4 7h9m5 0h2M4 17h2m5 0h9"/><circle cx="15.5" cy="7" r="2.5"/><circle cx="8.5" cy="17" r="2.5"/>',
  offers: '<path d="M12 4v16M7 20h10M5 7h14M5 7l-2.500 6h5zM19 7l-2.500 6h5z"/>',
  bills: '<path d="M6 3h9l4 4v14H6zM14 3v5h5M9 12h7M9 16h7"/>',
  solar: '<path d="M4 20 7 9h10l3 11zM5.500 14.500h13M12 9v11"/><path d="M12 2v3M6 4l1.500 2M18 4l-1.500 2"/>',
  close: '<path d="M6 6l12 12M18 6 6 18"/>',
  warn: '<path d="M12 4 2.500 20h19zM12 10v4.500m0 2.500v.010"/>',
  upload: '<path d="M12 16V5m-4 4 4-4 4 4M4 16v4h16v-4"/>',
};
const icon = (name) => `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name]}</svg>`;

const NO_CHANGES = {
  band_shift_percent: 0, shift_to_solar_kwh_year: 0, solar_production_percent: 0, battery_capture_percent: 0, extra_kwh_month: 0,
  gas_saving_percent: 0, market_price_percent: 0, gas_market_price_percent: 0, temperature_delta_c: 0, heating_slots: null,
};
const POPUPS = ["simulator", "offers", "bills", "solar"];
const PRESET_SOLAR_KWH = 1500;
const bandClass = (i) => `band${i % 6}`;

/* ==== The card ==== */

class EnergyBillsCard extends HTMLElement {
  static getConfigElement() { return document.createElement(EDITOR_TAG); }
  static getStubConfig() { return { mode: "full" }; }

  setConfig(config) {
    if (config.mode && !["full", "compact"].includes(config.mode)) throw new Error("mode: full or compact");
    this._config = { mode: "full", section: "home", ...config };
    /* Shared with the cards inside the pop-ups: a change is seen everywhere. */
    this._shared ??= { summary: null, error: "", busy: "", changes: { ...NO_CHANGES }, offer: null, sim: null, duplicates: [], progress: null };
    this._view ??= { spend: "bills", usage: "electricity", add: "text", sel: {}, open: null, confirm: null };
    if (!this.shadowRoot) {
      this.attachShadow({ mode: "open" }).innerHTML = `<style>${CSS}</style><div class="page"></div><div class="toast" role="status" hidden></div>`;
      this._listen();
    }
    this._signature = null;
    if (this._hass) this.hass = this._hass;
  }
  getCardSize() { return this._config?.mode === "compact" ? 4 : 16; }
  getGridOptions() { return { columns: "full", rows: "auto", min_columns: 4 }; }
  disconnectedCallback() { this._removePopup(); }

  set hass(hass) {
    const before = this._hass;
    this._hass = hass;
    const words = !this._words || before.locale !== hass.locale || before.language !== hass.language || before.config !== hass.config;
    if (words) this._words = new Words(hass, this._shared.summary?.currency);
    if (!before || before.themes !== hass.themes) this.toggleAttribute("dark", !!hass.themes?.darkMode);
    if (this._popup) this._popup.card.hass = hass;
    if (!this._parent) {
      const signature = Object.values(hass.states).filter((s) => s.attributes.entry_id === this._entryId).map((s) => `${s.state}${s.last_updated}`).join("|");
      if (!before || signature !== this._signature || !this._shared.summary) { this._signature = signature; this._load(); }
    }
    if (words || [...(this._used || [])].some((id) => before.states[id] !== hass.states[id])) this._draw();
  }
  get hass() { return this._hass; }

  /* ---- data ---- */
  get _entryId() {
    if (this._config.entry_id) return this._config.entry_id;
    const { entities = {}, states = {} } = this._hass || {};
    for (const id in states) if (entities[id]?.platform === DOMAIN && states[id].attributes.entry_id) return states[id].attributes.entry_id;
    return null;
  }
  get a() { return this._shared.summary?.analytics; }
  get gasUnit() { return this.a.gas_unit; }
  _state(id) { if (!id) return null; (this._used ??= new Set()).add(id); const s = this._hass?.states?.[id]; return s && !["unknown", "unavailable"].includes(s.state) ? s : null; }

  async _fetch(path, options) {
    const response = await this._hass.fetchWithAuth(`/api/${DOMAIN}/${encodeURIComponent(this._entryId)}/${path}?language=${encodeURIComponent(this._words.language)}`, options);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || this._words.t("err_server", { status: response.status }));
    return data;
  }
  static _json(body) { return { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }; }

  async _load() {
    const s = this._shared;
    if (this._loading) return;
    if (!this._entryId) { s.error = this._words.t("err_missing"); return this._draw(); }
    this._loading = true;
    try {
      this._setSummary((await this._fetch("summary")).summary);
      s.error = "";
    } catch (err) {
      s.error = this._words.t("err_load");
      console.warn(CARD_TAG, err);
    } finally {
      this._loading = false;
      this._everywhere();
    }
  }
  _setSummary(summary) {
    const s = this._shared;
    s.summary = summary;
    if (s.offer && !summary.offers.some((o) => o.id === s.offer)) s.offer = null;
    const root = this._parent || this;
    root._words = new Words(this._hass, summary.currency);
    this._simulate();
  }

  /* One request at a time: while it runs the buttons are off and say what is going on. */
  async _call(busy, path, options, done) {
    const s = this._shared;
    if (s.busy) return;
    s.busy = busy;
    this._everywhere();
    try {
      const data = await this._fetch(path, options);
      if (data.summary) this._setSummary(data.summary);
      const [text, bad] = [].concat(done(data));
      this._toast(data.answer?.from_backup ? `${text} ${this._words.t("by_backup", { model: data.answer.model_name })}` : text, bad);
    } catch (err) {
      this._toast(err?.message || this._words.t("err_none"), true);
    } finally {
      s.busy = "";
      this._everywhere();
    }
  }
  /* One request for each file: an error or an interruption costs only that one. */
  async _uploadBills(files) {
    const s = this._shared, w = this._words, errors = [];
    let added = 0, waiting = 0, answer = null;
    if (s.busy) return;
    s.busy = "upload";
    for (const [index, file] of files.entries()) {
      s.progress = files.length > 1 ? { n: index + 1, total: files.length } : null;
      this._everywhere();
      const body = new FormData();
      body.append("file", file, file.name);
      try {
        const data = await this._fetch("bills", { method: "POST", body });
        this._setSummary(data.summary);
        added += data.bills.length;
        waiting += data.duplicates.length;
        s.duplicates.push(...data.duplicates);
        answer = data.answer || answer;
      } catch (err) {
        errors.push(err?.message || w.t("err_none"));
      }
    }
    s.busy = "";
    s.progress = null;
    const text = [
      errors.length ? (files.length > 1 ? w.t("bill_failed", { ok: added, bad: errors.length, error: errors[0] }) : errors[0]) : added ? w.plural("bill_added", added) : "",
      waiting ? w.plural("decide", waiting) : "",
      answer?.from_backup ? w.t("by_backup", { model: answer.model_name }) : "",
    ];
    this._toast(text.filter(Boolean).join(" "), errors.length > 0);
    this._everywhere();
  }
  _addedOffer(d) {
    const s = this._shared, w = this._words;
    if (!d.offer) { s.duplicates.push(...d.duplicates); return w.plural("decide", d.duplicates.length); }
    s.offer = d.offer.id;
    this._simulate();
    return w.t("offer_added", { name: d.offer.name });
  }
  async _decide(token, action) {
    const s = this._shared, { meter } = s.duplicates.find((x) => x.token === token), done = { replace: "replaced", keep: "kept", other_meter: "kept", discard: "discarded" }[action];
    await this._call("decide", `pending/${encodeURIComponent(token)}`, EnergyBillsCard._json({ action, meter }), () => this._words.t(done));
    s.duplicates = s.duplicates.filter((x) => x.token !== token);
    this._everywhere();
  }

  /* ---- simulator ---- */
  _changesMade() { const c = this._shared.changes; return Object.keys(NO_CHANGES).some((k) => c[k] !== NO_CHANGES[k]); }
  _changed() { return !!this._shared.offer || this._changesMade(); }
  _change(changes) { this._shared.changes = { ...this._shared.changes, ...changes }; this._simulate(); }
  /* The integration computes. While a slider moves, only the latest position is asked for. */
  async _simulate() {
    const s = this._shared;
    if (!this._changed()) { s.sim = null; s.asked = null; return; }
    s.asked = { changes: s.changes, offer_id: s.offer };
    if (s.simulating) return;
    s.simulating = true;
    try {
      while (s.asked) {
        const asked = s.asked;
        s.asked = null;
        const sim = await this._fetch("simulate", EnergyBillsCard._json(asked));
        s.sim = this._changed() ? sim : null;
        this._everywhere();
      }
    } catch (err) {
      s.asked = null;
      this._toast(err?.message || this._words.t("err_none"), true);
    } finally {
      s.simulating = false;
    }
  }
  _heating() { return this.a.profile.heating; }
  _slots() { return this._shared.changes.heating_slots || this._heating().slots || []; }
  _evaluations() {
    const s = this._shared, offers = new Map(s.summary.offers.map((o) => [o.id, o]));
    return (s.sim?.evaluations || s.summary.evaluations).filter((e) => offers.has(e.offer_id)).map((e) => ({ ...e, offer: offers.get(e.offer_id) }));
  }

  /* ---- drawing ---- */
  _everywhere() { const root = this._parent || this; root._draw(); if (root._popup?.card instanceof EnergyBillsCard) { root._popup.card._words = root._words; root._popup.card._draw(); } }
  _draw() {
    if (!this.shadowRoot || !this._words) return;
    this._used = new Set();
    const s = this._shared, w = this._words, compact = this._config.mode === "compact" && !this._parent, page = document.createElement("div");
    page.className = `page ${compact ? "compact" : ""}`;
    try {
      page.innerHTML = !s.summary ? `<section class="empty"><p>${s.error ? `${esc(s.error)}</p><button class="btn" data-act="reload">${w.t("retry")}</button>` : `${w.t("loading")}</p>`}</section>`
        : compact ? this.vCompact() : { home: () => this.vHome(), simulator: () => this.vSimulator(), offers: () => this.vOffers(), bills: () => this.vBills() }[this._config.section]();
    } catch (err) {
      console.error(CARD_TAG, err);
      page.innerHTML = `<section class="empty"><p>${esc(w.t("err_view", { detail: err.message }))}</p></section>`;
    }
    morph(this.shadowRoot.querySelector(".page"), page);
  }
  _toast(text, error = false) {
    const root = this._parent || this, el = (root._popup?.card instanceof EnergyBillsCard ? root._popup.card : root).shadowRoot.querySelector(".toast");
    clearTimeout(root._toastTimer);
    el.className = `toast ${error ? "error" : ""}`;
    el.textContent = text;
    el.hidden = false;
    root._toastTimer = setTimeout(() => (el.hidden = true), error ? 12000 : 6000);
  }

  row(name, help, value, wide = false) { return `<div class="row ${wide ? "wide" : ""}"><div class="txt"><b>${name}</b>${help ? `<span>${help}</span>` : ""}</div><div class="ctl">${value}</div></div>`; }
  seg(attr, current, items, label) { return `<div class="seg" role="radiogroup" aria-label="${label}">${items.map(([k, t]) => `<button role="radio" aria-checked="${k === current}" data-${attr}="${k}">${t}</button>`).join("")}</div>`; }
  slider(key, name, help, min, max, step, show, scale = 1) {
    const v = Math.round((this._shared.changes[key] * scale) / step) * step, q = (x) => ((x - min) / (max - min)) * 100, zero = Math.max(min, Math.min(max, 0));
    return `<div class="row wide"><div class="slide"><b>${name}</b><output>${v === 0 ? this._words.t("as_now").toLowerCase() : show(v)}</output></div>${help ? `<span class="help">${help}</span>` : ""}<input type="range" min="${min}" max="${max}" step="${step}" value="${v}" data-change="${key}" data-scale="${scale}" aria-label="${esc(name)}" style="--a:${Math.min(q(zero), q(v))}%;--b:${Math.max(q(zero), q(v))}%"></div>`;
  }
  /* Stacked columns in HTML: texts stay readable on a phone. items: {id,label,segs:[[class,value]],faint,mark} */
  columns(key, items, fmt, { height = 220, every = 1 } = {}) {
    if (!items.length) return "";
    const tot = (i) => i.segs.reduce((s, [, v]) => s + (v || 0), 0), max = Math.max(...items.map((i) => Math.max(tot(i), i.mark || 0)), 1e-9);
    const raw = max / 4, mag = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((m) => m >= raw), top = Math.ceil(max / step) * step, sel = this._view.sel[key];
    return `<div class="chart" style="--h:${height}px"><div class="axis">${Array.from({ length: Math.round(top / step) + 1 }, (_, i) => `<span style="bottom:${((i * step) / top) * 100}%">${fmt(i * step)}</span>`).join("")}</div>
      <div class="cols" style="--lines:${Math.round(top / step)}">${items.map((i, n) => `<button data-col="${key}" data-id="${esc(i.id)}" aria-pressed="${sel === i.id}" aria-label="${esc(i.label)}: ${fmt(tot(i))}" class="${i.faint ? "faint" : ""} ${i.first ? "first" : ""}"><span class="stack">${i.mark ? `<u style="bottom:${(i.mark / top) * 100}%"></u>` : ""}${i.segs.map(([c, v]) => (v > 0 ? `<i class="${c}" style="height:${(v / top) * 100}%"></i>` : "")).join("")}</span><small class="${n % every ? "skip" : ""}">${esc(i.short || i.label)}</small></button>`).join("")}</div></div>`;
  }
  legend(items) { return `<p class="legend">${items.map(([c, t]) => `<span class="${c}">${esc(t)}</span>`).join("")}</p>`; }
  split(items) { return `<div class="split">${items.filter((x) => x[1] > 0).map(([c, v]) => `<i class="${c}" style="flex:${v}"></i>`).join("")}</div>`; }
  hbar(c, name, sub, v, max, text) { return `<div class="hbar ${c}"><span>${name}${sub ? `<small>${sub}</small>` : ""}</span><i><u style="width:${max > 0 ? (v / max) * 100 : 0}%"></u></i><b>${text}</b></div>`; }
  _select(key, items, preferred) { const sel = this._view.sel; if (!items.some((i) => i.id === sel[key])) sel[key] = preferred ?? items.at(-1)?.id; return items.find((i) => i.id === sel[key]); }
  _kwh(v) { return this._words.number(v, 0, "kWh"); }
  _gas(v) { return this._words.number(v, 0, this.gasUnit); }
  /* Which of electricity, gas and fees this home has ever paid. */
  _services() {
    const { history, forecast } = this.a, some = (f) => [...history, ...forecast].some(f);
    return { electricity: some((x) => x.electricity || x.kwh), gas: some((x) => x.gas || x.gas_quantity), fees: some((x) => x.fees || x.other) };
  }
  _costs(x) { return [["power", x.electricity], ["gas", x.gas], ["fees", (x.fees || 0) + (x.other || 0)]]; }
  _costLegend(...more) { const s = this._services(), w = this._words; return this.legend([...(s.electricity ? [["power", w.t("electricity")]] : []), ...(s.gas ? [["gas", w.t("gas")]] : []), ...(s.fees ? [["fees", w.t("fees")]] : []), ...more]); }
  _detail(title, kind, d, note) {
    const s = this._services(), w = this._words;
    return `<div class="detail" aria-live="polite"><div><b>${esc(title)}</b><span>${kind}</span></div><div><b>${w.money(d.total)}</b><span>${note}</span></div>${s.electricity ? `<div class="power"><b>${w.money(d.electricity, true)}</b><span>${w.t("electricity_use", { use: this._kwh(d.kwh) })}</span></div>` : ""}${s.gas ? `<div class="gas"><b>${w.money(d.gas, true)}</b><span>${w.t("gas_use", { use: this._gas(d.gas_quantity) })}</span></div>` : ""}</div>`;
  }

  _yearBefore(x) {
    if (!x?.period_start) return null;
    const year = `${Number(x.period_start.slice(0, 4)) - 1}${x.period_start.slice(4, 7)}`;
    return this.a.history.find((b) => b.period_start.startsWith(year) && b.period_end.slice(5, 7) === x.period_end.slice(5, 7)) || null;
  }
  billChart(sim) {
    const { history, forecast } = this.a, w = this._words, simulated = new Map((sim?.forecast || []).map((x) => [x.id, x]));
    const items = [...history, ...forecast].map((x, i) => { const data = simulated.get(x.id) || x, faint = i >= history.length; return { id: x.id, label: w.months(x.period_start, x.period_end), short: w.tick(x.period_start), faint, first: i === history.length, mark: sim && faint ? x.total : 0, segs: this._costs(data), data }; });
    const cur = this._select("bill", items, forecast[0]?.id), d = cur?.data, before = this._yearBefore(d);
    const note = !d ? "" : sim && cur.faint ? w.t("with_changes", { amount: w.money(d.delta, false, "exceptZero") }) : before?.total ? w.t("than_year_ago", { percent: w.percent(((d.total - before.total) / before.total) * 100, 0, "exceptZero") }) : w.t("in_total");
    return `${this._costLegend(["future", w.t("forecast")], ...(sim ? [["line", w.t("unchanged")]] : []))}${this.columns("bill", items, (v) => w.money(v, true), { every: Math.ceil(items.length / 14) })}${d ? this._detail(cur.label, w.t(cur.faint ? "expected" : "billed"), d, note) : ""}`;
  }

  /* ---- page ---- */
  /* False when the price of this moment stands for a whole year. */
  _averagePrices() { const m = this.a.tariff.market; return m.is_average && m.gas_is_average; }
  _priceNotes() {
    const w = this._words, m = this.a.tariff.market;
    return `${this._averagePrices() ? "" : `<p class="note">${w.t("price_now_note")}</p>`}${m.unreadable.map((entity) => `<p class="note">${w.t("price_unreadable", { entity: esc(entity), currency: w.currency })}</p>`).join("")}`;
  }
  vDuplicates(kind) {
    const w = this._words, off = this._shared.busy ? "disabled" : "";
    return this._shared.duplicates.filter((x) => x.kind === kind).map(({ token, new: n, existing: o, count, actions, meters, meter }) => {
      const text = kind === "offer" ? w.t("already_offer", { name: esc(n.name) }) : w.plural("already_bill", count, { period: w.months(n.period_start, n.period_end), supplier: esc(n.supplier || "–"), amount: w.money(n.total), old: w.money(o.total) });
      // More than one meter on those days: first the meter, then what to do with its bill.
      const several = meters.length > 1, amounts = ({ id }) => {
        const b = this._shared.summary.bills.find((x) => x.id === id);
        return b ? [w.money(b.total), b.electricity.kwh > 0 && w.number(b.electricity.kwh, 0, "kWh"), b.gas.quantity > 0 && this._gas(b.gas.quantity)].filter(Boolean).join(", ") : "–";
      };
      const which = several ? `<div class="chips which" role="group" aria-label="${w.t("which_meter")}"><b>${w.t("which_meter")}</b>${meters.map((b) => `<button data-which="${esc(b.id)}" data-token="${esc(token)}" aria-pressed="${meter === b.id}">${amounts(b)}</button>`).join("")}</div>` : "";
      return `<div class="notice">${icon("warn")}<span>${text}</span>${which}${actions.map((k) => `<button class="btn" data-decide="${k}" data-token="${esc(token)}" ${several && !meter && (k === "keep" || k === "replace") ? "disabled" : off}>${w.t(k !== "keep" ? k : kind === "bill" ? "keep_correction" : "keep_both")}</button>`).join("")}</div>`;
    }).join("");
  }
  vNotices() {
    const s = this._shared.summary, w = this._words, c = this.a.contract, section = this._config.section, out = [];
    if ((c.expired || c.expiring_soon) && ["home", "offers"].includes(section)) {
      const best = this._evaluations().find((e) => e.result), saving = best && !this._changed() ? -best.result.annual.delta : 0, advice = !saving || saving < 0 ? "" : best.result.estimated || !this._averagePrices() ? w.t("save_maybe", { offer: esc(best.offer.name) }) : w.t("save_with", { offer: esc(best.offer.name), amount: w.money(saving, true) });
      out.push(`<p class="notice">${icon("warn")}<span>${w.t(c.expired ? "expired" : "expiring", { date: w.date(c.expiry_date) })}${advice ? ` ${advice}` : ""}</span>${section === "offers" ? "" : `<button class="btn" data-open="offers">${w.t("compare_offers")}</button>`}</p>`);
    }
    if (!s.can_read && s.can_change) out.push(`<p class="notice">${icon("warn")}<span>${w.t("no_reader")}</span>${this._hass.user?.is_admin === false ? "" : `<button class="btn" data-act="config">${w.t("configure")}</button>`}</p>`);
    return out.join("");
  }
  vHome() {
    const a = this.a, w = this._words, s = this._shared.summary, r = a.rolling_12m, n = a.next_bill, f = a.annual_forecast, l = a.latest_bill, busy = this._shared.busy, has = this._services();
    const tools = `<div class="tools">${POPUPS.map((k) => `<button data-open="${k}" aria-haspopup="dialog">${icon(k)}<span>${w.t(k === "solar" ? "solar_short" : k)}</span></button>`).join("")}</div>`;
    if (!s.bills.length || !a.history.length) return `<header><div class="lead"><h1>${w.t("title")}</h1></div>${tools}</header>${this.vNotices()}<section class="empty"><p>${w.t(s.bills.length ? "only_other" : "first_bill")}</p><button class="btn" data-open="bills">${w.t("add_a_bill")}</button></section>${this.vSun()}${this.vLoads()}`;
    const due = parseDay(l.due_date), before = this._yearBefore(n), part = (c, name, cost, sub) => `<div class="part ${c}"><span>${name}</span><b>${w.money(cost, true)}</b><small>${sub}</small></div>`;
    return `<header><div class="lead"><h1>${w.t("title")}</h1><p>${due && due > new Date() ? w.t("last_bill_due", { amount: w.money(l.total), date: w.date(l.due_date) }) : w.t("last_bill", { amount: w.money(l.total), period: w.months(l.period_start, l.period_end) })}</p></div>${tools}</header>${this.vNotices()}
      <div class="two"><section><h2>${w.t("next_bill")}</h2><div class="big"><b>${w.money(n.total, true)}</b><span>${w.months(n.period_start, n.period_end)}</span></div>
        ${this.progress(n)}<p class="note">${w.t("day_of", { day: n.days_elapsed, total: n.total_days })} ${before?.total ? w.t("year_before", { percent: w.percent(((n.total - before.total) / before.total) * 100, 0, "exceptZero"), amount: w.money(before.total, true) }) : ""} <button class="link" data-act="recalculate" ${busy ? "disabled" : ""}>${w.t(busy === "recalculate" ? "recalculating" : "recalculate")}</button></p>
        <div class="parts">${has.electricity ? part("power", w.t("electricity"), n.electricity, this._kwh(n.kwh)) : ""}${has.gas ? part("gas", w.t("gas"), n.gas, this._gas(n.gas_quantity)) : ""}${n.fees > 0 ? part("fees", w.t("fee"), n.fees, w.t("on_bill")) : ""}</div></section>
      <section><h2>${w.t("one_year")}</h2><div class="big"><b>${w.money(r.total, true)}</b><span>${w.plural("last_months", r.months_covered, { amount: w.money(r.monthly_average, true) })}</span></div>${this.split(this._costs(r))}
        ${this.row(w.t("next_12"), w.t("next_12_help"), `<b>${w.money(f.total, true)}</b>${f.delta !== null ? ` <span class="${f.delta > 0 ? "bad" : "good"}">${w.percent(f.delta_percent, 1, "exceptZero")}</span>` : ""}`)}
        ${r.electricity_price ? this.row(w.t("price_electricity"), w.t("price_help"), `<b>${w.price(r.electricity_price, "kWh")}</b>`) : ""}${r.gas_price ? this.row(w.t("price_gas"), w.t("price_help"), `<b>${w.price(r.gas_price, this.gasUnit)}</b>`) : ""}${r.other_services ? this.row(w.t("other_services"), w.t("other_services_help"), `<b>${w.money(r.other_services, true)}</b>`) : ""}</section></div>
      ${this.vSpend()}<div class="two">${this.vNow()}${this.vSun()}</div><div class="two">${this.vUsage()}${this.vLoads()}</div>${this.vDay()}`;
  }
  progress(n) { return `<div class="progress" role="img" aria-label="${this._words.t("day_of", { day: n.days_elapsed, total: n.total_days })}"><i style="width:${n.total_days ? (n.days_elapsed / n.total_days) * 100 : 0}%"></i></div>`; }
  vSpend() {
    const view = this._view.spend, a = this.a, w = this._words;
    let body;
    if (view === "bills") body = this.billChart(null);
    else if (view === "months") {
      const items = a.monthly.map((m) => ({ id: m.month, label: w.months(`${m.month}-01`), short: w.tick(`${m.month}-01`), segs: this._costs(m), data: m }));
      const cur = this._select("month", items);
      body = `${this._costLegend()}${this.columns("month", items, (x) => w.money(x, true), { every: Math.max(2, Math.ceil(items.length / 12)) })}${cur ? this._detail(cur.label, w.t("month"), cur.data, w.t("in_total")) : ""}`;
    } else {
      const max = Math.max(...a.year_over_year.flatMap((x) => [x.previous.total, x.current.total]), 1), has = this._services();
      const side = (c, x) => this.hbar(c, w.months(x.period_start, x.period_end), [has.electricity && this._kwh(x.kwh), has.gas && this._gas(x.gas_quantity)].filter(Boolean).join(", "), x.total, max, w.money(x.total, true));
      body = a.year_over_year.length ? `<div class="yoy">${a.year_over_year.map((x) => `<div><div class="yhead"><b>${w.season(x.current.period_start, x.current.period_end)}</b><span class="${x.delta > 0 ? "bad" : "good"}">${w.money(x.delta, false, "exceptZero")}, ${w.percent(x.delta_percent, 0, "exceptZero")}</span></div>${side("prev", x.previous)}${side("curr", x.current)}</div>`).join("")}</div>` : `<p class="note">${w.t("yoy_empty")}</p>`;
    }
    return `<section class="gap"><div class="head"><h2>${w.t("spending")}</h2>${this.seg("spend", view, [["bills", w.t("by_bill")], ["months", w.t("by_month")], ["years", w.t("by_year")]], w.t("spending_view"))}</div>${body}</section>`;
  }
  /* For example "Mon–Fri 08:00–19:00". */
  _hours(name) {
    const band = this._shared.summary.bands.find((b) => b.name === name), w = this._words;
    if (!band) return "";
    if (!band.periods.length) return w.t("other_hours");
    return band.periods.map((p) => {
      const days = WEEKDAYS.filter((d) => !p.days?.length || p.days.includes(d)), at = days.map((d) => WEEKDAYS.indexOf(d)), whole = at.at(-1) - at[0] === at.length - 1;
      const text = days.length === 7 ? w.t("every_day") : days.length > 2 && whole ? `${w.weekday(days[0])}–${w.weekday(days.at(-1))}` : days.map((d) => w.weekday(d)).join(", ");
      return `${text} ${p.start.slice(0, 5)}–${p.end.slice(0, 5)}`;
    }).join("; ");
  }
  vNow() {
    const c = this._config, w = this._words, { market, band_contract_prices: own } = this.a.tariff;
    const live = [["from_sun", c.solar_power], ["home_uses", c.house_power], ["battery", c.battery_level]].map(([k, id]) => [w.t(k), this._state(id)]).filter(([, s]) => s && known(s.state)).map(([n, s]) => { const unit = s.attributes.unit_of_measurement || ""; return `<div><span>${n}</span><b>${w.number(s.state, unit === "kW" ? 1 : 0, unit)}</b></div>`; });
    const mine = Object.keys(own).length > 0, prices = mine ? own : market.bands, max = Math.max(...Object.values(prices), 1e-9);
    const bands = this.a.bands.filter((n) => known(prices[n])).map((n) => this.hbar(bandClass(this.a.bands.indexOf(n)), n === market.current_band ? w.t("now_band", { band: esc(n) }) : esc(n), esc(this._hours(n)), prices[n], max, w.price(prices[n], "kWh")));
    const price = known(market.price_now ?? market.price) ? this.row(w.t("market_price"), market.is_average && known(market.price_now) ? w.t("market_average_30", { price: w.price(market.price, "kWh") }) : w.t("market_help"), `<b>${w.price(market.price_now ?? market.price, "kWh")}</b>`) : "";
    return `<section><h2>${w.t("now")}</h2>${live.length ? `<div class="facts">${live.join("")}</div>` : ""}${price}${bands.length ? `${mine ? `<p class="note">${w.t("band_prices")}</p>` : ""}${bands.join("")}` : ""}${this._priceNotes()}${live.length || price || bands.length || market.unreadable.length ? "" : `<p class="note">${w.t("now_empty")}</p>`}</section>`;
  }
  vSun() {
    const p = this.a.solar_12m, b = this.a.profile.battery, w = this._words;
    if (!p.produced_kwh) return this.a.history.length ? `<section><h2>${w.t("solar_short")}</h2><p class="note">${w.t("solar_none")}</p></section>` : "";
    return `<section class="${this.a.history.length ? "" : "gap"}"><div class="head"><h2>${w.plural("solar_year", p.months_covered)}</h2><button class="link" data-open="solar">${w.t("worth_more")}</button></div>${known(p.savings) ? `<div class="big"><b class="good">${w.money(p.savings, true)}</b><span>${w.t("saved")}</span></div>` : ""}${this.split([["sun", p.self_consumed_kwh], ["sold", p.exported_kwh]])}
      ${this.row(w.t("used_home"), w.t("used_home_help", { percent: w.percent(p.self_consumption_percent), total: this._kwh(p.produced_kwh) }), `<b>${this._kwh(p.self_consumed_kwh)}</b>`)}${known(p.exported_kwh) ? this.row(w.t("sold"), w.t("sold_help"), `<b>${this._kwh(p.exported_kwh)}</b>`) : ""}${known(p.imported_kwh) ? this.row(w.t("bought"), w.t("bought_help", { percent: w.percent(p.self_sufficiency_percent) }), `<b>${this._kwh(p.imported_kwh)}</b>`) : ""}${b.discharged_kwh ? this.row(w.t("through_battery"), b.roundtrip_percent ? w.t("through_battery_help", { percent: w.percent(b.roundtrip_percent) }) : "", `<b>${this._kwh(b.discharged_kwh)}</b>`) : ""}</section>`;
  }
  vUsage() {
    const w = this._words, has = this._services(), names = this.a.bands, views = [["electricity", has.electricity], ["gas", has.gas], ["prices", true]].filter((x) => x[1]).map(([k]) => [k, w.t(k)]);
    const view = views.some(([k]) => k === this._view.usage) ? this._view.usage : views[0][0], rows = this.a.history, every = Math.ceil(rows.length / 10);
    const chart = (rowsOf, fmt, height) => this.columns("use", rows.map((x) => ({ id: x.id, label: w.months(x.period_start, x.period_end), short: w.tick(x.period_start), segs: rowsOf(x) })), fmt, { height, every });
    const d = this._select("use", rows), period = w.months(d.period_start, d.period_end), whole = (v) => w.number(v, 0);
    let body, info;
    if (view === "electricity") {
      const split = names.some((n) => rows.some((x) => x.bands[n]));
      const segs = (x) => (split && Object.keys(x.bands).length ? names.map((n, i) => [bandClass(i), x.bands[n]]) : [["power", x.kwh]]);
      const [top, kwh] = Object.entries(d.bands).filter(([n]) => names.includes(n)).sort((x, y) => y[1] - x[1])[0] || [];
      body = `${this.legend(split ? names.map((n, i) => [bandClass(i), n]) : [["power", w.t("electricity")]])}${chart(segs, whole, 190)}`;
      info = top && d.kwh ? w.t("usage_band", { period, use: this._kwh(d.kwh), percent: w.percent((kwh / d.kwh) * 100), band: esc(top) }) : w.t("usage_electricity", { period, use: this._kwh(d.kwh) });
    } else if (view === "gas") {
      body = `${this.legend([["gas", w.t("gas")]])}${chart((x) => [["gas", x.gas_quantity]], whole, 190)}`;
      info = w.t("usage_gas", { period, use: this._gas(d.gas_quantity) });
    } else {
      const price = (v) => w.number(v, 2), units = { power: `${w.symbol}/kWh`, gas: `${w.symbol}/${this.gasUnit}` };
      body = `${has.electricity ? `${this.legend([["power", w.t("electricity_per", { unit: units.power })]])}${chart((x) => [["power", x.electricity_price]], price, 110)}` : ""}${has.gas ? `${this.legend([["gas", w.t("gas_per", { unit: units.gas })]])}${chart((x) => [["gas", x.gas_price]], price, 110)}` : ""}`;
      info = w.t("usage_prices", { period, list: [d.electricity_price && `${w.t("electricity").toLowerCase()} ${w.price(d.electricity_price, "kWh")}`, d.gas_price && `${w.t("gas").toLowerCase()} ${w.price(d.gas_price, this.gasUnit)}`].filter(Boolean).join(", ") });
    }
    return `<section><div class="head"><h2>${w.t("usage")}</h2>${this.seg("usage", view, views, w.t("usage_view"))}</div>${body}<p class="note">${info}</p></section>`;
  }
  vLoads() {
    const w = this._words, list = this.a.profile.devices.slice(0, 8), max = Math.max(...list.map((x) => x.kwh), 1), price = this.a.rolling_12m.electricity_price;
    if (!list.length && !this.a.history.length) return "";
    return `<section class="${this.a.history.length ? "" : "gap"}"><h2>${w.t("loads")}</h2>${list.length ? list.map((x) => this.hbar("power", esc(x.name), x.shiftable ? w.t("shiftable") : "", x.kwh, max, this._kwh(x.kwh))).join("") : `<p class="note">${w.t("loads_empty")}</p>`}${list.length && price ? `<p class="note">${w.t("per_100", { amount: w.money(price * 100, true) })}</p>` : ""}</section>`;
  }
  vDay() {
    const hours = this.a.profile.hourly, w = this._words;
    if (hours.length !== 24) return "";
    const items = hours.map((x) => { const grid = Math.min(x.house_kwh, x.imported_kwh), battery = Math.min(x.house_kwh - grid, x.battery_kwh), sun = Math.max(0, x.house_kwh - grid - battery), id = String(x.hour).padStart(2, "0"); return { id, label: w.t("at_hour", { hour: `${id}:00` }), short: id, segs: [["grid", grid], ["bat", battery], ["sun", sun]], data: { ...x, grid, battery, sun } }; });
    const d = this._select("hour", items, String(new Date().getHours()).padStart(2, "0")).data, k = (v) => w.number(v, 2, "kWh"), stored = items.some((i) => i.data.battery > 0), sunny = items.some((i) => i.data.sun > 0);
    return `<section class="gap"><h2>${w.t("day")}</h2><p class="note">${w.t("day_help")}</p>${this.legend([["grid", w.t("grid")], ...(stored ? [["bat", w.t("battery")]] : []), ...(sunny ? [["sun", w.t("sun")]] : [])])}${this.columns("hour", items, (v) => w.number(v, 2), { every: 3 })}
      <div class="detail"><div><b>${String(d.hour).padStart(2, "0")}:00</b><span>${d.band ? w.t("band_weekday", { band: esc(d.band) }) : ""}</span></div><div class="grid"><b>${k(d.grid)}</b><span>${w.t("from_grid")}</span></div>${stored ? `<div class="bat"><b>${k(d.battery)}</b><span>${w.t("from_battery")}</span></div>` : ""}${sunny ? `<div class="sun"><b>${k(d.sun)}</b><span>${d.exported_kwh > 0.01 ? w.t("sun_sold", { use: k(d.exported_kwh) }) : w.t("sun_part")}</span></div>` : ""}</div></section>`;
  }

  /* ---- simulator ---- */
  _presets() {
    const w = this._words, a = this.a, shift = a.tariff.band_shift, sells = a.solar_12m.exported_kwh > 0, cooler = w.fahrenheit ? -2 / 1.8 : -1;
    return [
      ...(a.tariff.gas ? [["cooler", w.t("p_cooler", { degrees: w.fahrenheit ? "2°" : "1°" }), { temperature_delta_c: cooler }]] : []),
      ...(shift ? [["shift", w.t("p_shift", { from: esc(shift.from), to: esc(shift.to) }), { band_shift_percent: 30 }]] : []),
      ...(sells ? [["solar", w.t("p_solar", { use: this._kwh(PRESET_SOLAR_KWH) }), { shift_to_solar_kwh_year: PRESET_SOLAR_KWH }], ["battery", w.t("p_battery"), { battery_capture_percent: 40 }]] : []),
    ];
  }
  vSimulator() {
    const w = this._words, a = this.a, c = this._shared.changes, f = a.annual_forecast, offers = this._shared.summary.offers, heating = this._heating(), slots = this._slots();
    if (!a.forecast.length) return `<section class="empty"><p>${w.t("need_bills")}</p></section>`;
    const changed = this._changed(), sim = this._shared.sim?.result, annual = sim?.annual || { total: f.total, delta: 0, delta_percent: 0 }, shares = sim?.band_shares || a.profile.bands.shares, shift = a.tariff.band_shift, sold = a.solar_12m.exported_kwh || 0;
    const sign = (v, text) => `${v > 0 ? "+" : "−"}${text}`, plus = (unit) => (v) => sign(v, w.number(Math.abs(v), 0, unit)), percent = (v) => w.percent(v, 0, "exceptZero");
    const degree = w.fahrenheit ? 1.8 : 1, warm = w.fahrenheit ? [-5, 5, 1] : [-3, 3, 0.5];
    const heat = !a.tariff.gas ? "" : `<section><h2>${w.t("heating")}</h2>${this.slider("temperature_delta_c", w.t("temperature"), `${known(heating.average_c) ? w.t("temperature_now", { value: w.degrees(heating.average_c) }) : w.t("temperature_help")} ${sim?.gas_saved > 0 ? w.t("gas_saved", { use: this._gas(sim.gas_saved) }) : ""}`, ...warm, (v) => sign(v, `${w.number(Math.abs(v), Number.isInteger(v) ? 0 : 1)}°`), degree)}${this.slider("gas_saving_percent", w.t("gas_saving"), w.t("gas_saving_help"), -30, 40, 5, (v) => percent(-v))}
        ${slots.length ? `<details><summary>${w.t("slots")}</summary><p class="note">${w.t("slots_help")}</p>${slots.map((s, i) => `<div class="slot"><input type="time" value="${esc(s.time)}" data-slot="${i}" aria-label="${w.t("slot_start", { n: i + 1 })}"><div class="step"><button data-temp="${i}:-1" aria-label="${w.t("less")}">−</button><output>${w.degrees(s.temperature)}</output><button data-temp="${i}:1" aria-label="${w.t("more")}">+</button></div>${slots.length > 1 ? `<button class="link" data-slotdel="${i}">${w.t("slot_remove")}</button>` : ""}</div>`).join("")}<div class="acts">${slots.length < 12 ? `<button class="btn" data-act="slot-add">${w.t("slot_add")}</button>` : ""}${c.heating_slots ? `<button class="btn" data-act="slot-reset">${w.t("slot_reset")}</button>` : ""}</div></details>` : ""}</section>`;
    const when = !shift && !sold ? "" : `<section><h2>${w.t("when")}</h2>${shift ? this.slider("band_shift_percent", w.t("shift", { to: esc(shift.to) }), w.t("shift_help", { from: esc(shift.from) }), 0, 60, 5, (v) => w.percent(v)) : ""}${sold ? this.slider("shift_to_solar_kwh_year", w.t("to_sun"), w.t("to_sun_help", { use: this._kwh(sold) }), 0, Math.max(500, Math.ceil(sold / 100) * 100), 100, (v) => w.t("per_year_unit", { value: this._kwh(v) })) : ""}${a.bands.length > 1 ? `<div class="row wide">${this.split(a.bands.map((n, i) => [bandClass(i), shares[n]]))}${this.legend(a.bands.map((n, i) => [bandClass(i), `${n} ${w.percent(shares[n] * 100)}`]))}</div>` : ""}</section>`;
    const system = !a.tariff.electricity ? "" : `<section><h2>${w.t("system")}</h2>${a.solar_12m.produced_kwh ? this.slider("solar_production_percent", w.t("production"), w.t("production_help"), -30, 60, 5, percent) : ""}${sold ? this.slider("battery_capture_percent", w.t("capture"), w.t("capture_help"), 0, 85, 5, (v) => w.percent(v)) : ""}${this.slider("extra_kwh_month", w.t("extra"), w.t("extra_help"), -200, 400, 25, (v) => w.t("per_month", { value: plus("kWh")(v) }))}</section>`;
    const tariff = `<section><h2>${w.t("tariff_section")}</h2>${this.row(w.t("tariff"), w.t(offers.length ? "tariff_try" : "tariff_none"), `<select data-offer data-sync aria-label="${w.t("tariff")}"><option value="">${w.t("yours_now")}</option>${this._evaluations().filter((e) => e.result).map(({ offer: o }) => `<option value="${esc(o.id)}" ${this._shared.offer === o.id ? "selected" : ""}>${esc([o.supplier, o.name].filter(Boolean).join(", "))}</option>`).join("")}</select>`, true)}${a.tariff.electricity ? this.slider("market_price_percent", w.t("wholesale_electricity"), w.t("wholesale_help"), -40, 60, 5, percent) : ""}${a.tariff.gas ? this.slider("gas_market_price_percent", w.t("wholesale_gas"), w.t("wholesale_help"), -40, 60, 5, percent) : ""}</section>`;
    return `<div class="result"><div class="big"><b>${w.money(annual.total, true)}</b><span>${w.t("next_year")}</span></div><div class="big ${!changed ? "" : annual.delta > 0 ? "bad" : "good"}"><b>${changed ? w.money(annual.delta, true, "exceptZero") : w.t("as_now")}</b><span>${changed ? w.t("per_year", { percent: w.percent(annual.delta_percent, 1, "exceptZero") }) : w.t("move_slider")}</span></div>${changed ? `<button class="btn" data-act="reset">${w.t("reset")}</button>` : ""}</div>
      ${sim?.estimated ? `<p class="note">${w.t("rough")}</p>` : ""}<div class="chips" aria-label="${w.t("examples")}">${this._presets().map(([k, t, p]) => `<button data-preset="${k}" aria-pressed="${!this._shared.offer && Object.keys(NO_CHANGES).every((x) => c[x] === (p[x] ?? NO_CHANGES[x]))}">${t}</button>`).join("")}</div>
      <section>${this.billChart(changed ? sim : null)}</section><div class="two gap">${heat}${when}${system}${tariff}</div>
      <p class="note">${w.t("baseline", { amount: w.money(f.total, true) })}</p>${this._priceNotes()}`;
  }

  /* ---- offers ---- */
  _terms(o) {
    const w = this._words, one = (terms, name, unit) => {
      if (!terms) return "";
      const bands = Object.values(terms.band_prices || {}), low = Math.min(...bands), high = Math.max(...bands);
      const price = terms.pricing_type === "indexed" ? w.t("indexed", { price: w.price(terms.spread, unit) }) : w.t("fixed", { price: known(terms.price) || low === high ? w.price(terms.price ?? low, unit) : `${w.number(low, 3)}–${w.price(high, unit)}` });
      return [`${name} ${price}`, bands.length > 1 && w.t("bands_n", { n: bands.length }), terms.all_in && w.t("all_in")].filter(Boolean).join(", ");
    };
    return [one(o.electricity, w.t("electricity"), "kWh"), one(o.gas, w.t("gas"), o.gas?.unit || this.gasUnit)].filter(Boolean).join(". ");
  }
  vOffers() {
    const s = this._shared.summary, w = this._words, busy = this._shared.busy, v = this._view, changes = this._changesMade(), list = this._evaluations(), ai = s.comparison;
    const now = (changes && this._shared.sim?.current?.annual) || this.a.annual_forecast, max = Math.max(now.total || 0, ...list.map((x) => x.result?.annual.total || 0), 1), ready = this.a.forecast.length;
    const costs = (x) => { const has = this._services(); return [has.electricity && `${w.t("electricity")} ${w.money(x.electricity, true)}`, has.gas && `${w.t("gas").toLowerCase()} ${w.money(x.gas, true)}`].filter(Boolean).join(", "); };
    const item = (c, name, sub, x, extra, acts) => `<article class="${c}"><div class="top"><div><h3>${name}</h3><p>${sub}</p></div>${x ? `<div class="sum"><b>${w.money(x.total, true)}</b><span>${w.t("a_year")}</span></div>` : ""}</div>${x ? `<div class="track">${this.split([...this._costs(x), ["rest", Math.max(0, max - x.total)]])}</div><div class="foot"><span>${costs(x)}</span>${extra}</div>` : extra}${acts}</article>`;
    const row = ({ offer: o, result, problem }) => {
      const x = result?.annual, d = x ? x.total - now.total : 0, sub = [o.supplier, w.t("months", { n: o.duration_months })].filter(Boolean).join(", ");
      const verdict = x ? `<b class="${d > 0 ? "bad" : "good"}">${w.t(d > 0 ? "more_money" : "less_money", { amount: w.money(Math.abs(d), true) })}${result.estimated ? `, ${w.t("rough_short")}` : ""}</b>` : problem ? `<p>${w.t(problem)}</p>` : "";
      return item(x && d < 0 ? "better" : "", `${esc(o.name)}${ai?.winner_offer_id === o.id ? ` <em>${w.t("advised", { name: esc(ai.provider_name) })}</em>` : ""}`, `${esc(sub)}. ${esc(this._terms(o))}.`, x, verdict,
        `<div class="acts">${x ? `<button class="btn" data-try="${esc(o.id)}">${w.t("try_it")}</button>` : ""}${!s.can_change ? "" : v.confirm === o.id ? `<button class="btn danger" data-offdel="${esc(o.id)}" ${busy ? "disabled" : ""}>${w.t("yes_delete")}</button><button class="btn" data-ask="">${w.t("cancel")}</button>` : `<button class="link" data-ask="${esc(o.id)}">${w.t("remove")}</button>`}</div>`);
    };
    return `${this.vNotices()}${this.vDuplicates("offer")}${changes ? `<p class="notice soft"><span>${w.t("offers_with_changes")}</span><button class="btn" data-act="reset">${w.t("reset")}</button></p>` : ""}
      <section><h2>${w.t("comparison")}</h2>${ready ? item("mine", w.t("your_tariff"), esc(this.a.contract.offer_name || this.a.latest_bill?.electricity?.offer_name || w.t("current")), now, "", "") : ""}${list.map(row).join("")}
        ${list.length ? "" : `<p class="note">${w.t("no_offers")}</p>`}${list.some((x) => x.result?.estimated) ? `<p class="note">${w.t("rough")}</p>` : ""}${this._priceNotes()}<p class="note">${w.t("offers_note")}</p></section>
      ${s.can_change ? `<div class="two gap"><section><div class="head"><h2>${w.t("add_offer")}</h2>${this.seg("add", v.add, [["text", w.t("as_text")], ["pdf", w.t("as_pdf")], ["form", w.t("by_hand")]], w.t("how_to_add"))}</div>${this.vAdd(busy)}</section>
      <section><h2>${w.t("opinion")}</h2><div class="row wide"><div class="txt"><span>${w.t("opinion_help", { name: esc(s.provider_name) })}</span></div><div class="ctl"><textarea id="wish" rows="2" aria-label="${w.t("opinion")}" placeholder="${w.t("wish")}"></textarea><button class="btn main" data-act="compare" ${busy || !s.can_read || !list.some((x) => x.result) ? "disabled" : ""}>${w.t(busy === "compare" ? "comparing" : "ask")}</button></div></div>${this.vVerdict(ai)}</section></div>` : ai?.headline ? `<section class="gap">${this.vVerdict(ai)}</section>` : ""}`;
  }
  vVerdict(ai) {
    if (!ai?.headline) return "";
    const w = this._words, name = (id) => (id === "current" ? w.t("your_tariff") : this._shared.summary.offers.find((o) => o.id === id)?.name || id), list = (items) => esc(`${items.map((x) => x.replace(/\.$/, "")).join(". ")}.`);
    return `<div class="verdict"><h3>${esc(ai.headline)}</h3>${ai.from_backup ? `<p class="note">${w.t("by_backup", { model: esc(ai.model_name) })}</p>` : ""}${ai.summary.length ? `<ul>${ai.summary.map((b) => `<li>${esc(b)}</li>`).join("")}</ul>` : ""}${Object.entries(ai.offers).map(([id, n]) => `<details><summary>${esc(name(id))}${n.risk ? `, ${w.t(`risk_${n.risk}`)}` : ""}</summary>${n.verdict ? `<p>${esc(n.verdict)}</p>` : ""}${n.pros.length ? `<p><b>${w.t("pros")}</b> ${list(n.pros)}</p>` : ""}${n.cons.length ? `<p><b>${w.t("cons")}</b> ${list(n.cons)}</p>` : ""}</details>`).join("")}${ai.tips.length ? `<p><b>${w.t("tips")}</b> ${list(ai.tips)}</p>` : ""}</div>`;
  }
  vAdd(busy) {
    const v = this._view.add, w = this._words, wait = busy === "offer", off = busy ? "disabled" : "", read = busy || !this._shared.summary.can_read ? "disabled" : "";
    if (v === "text") return `<div class="form"><textarea id="offer-text" rows="5" aria-label="${w.t("offer_text")}" placeholder="${w.t("paste")}"></textarea><button class="btn main" data-act="offer-text" ${read}>${w.t(wait ? "reading" : "read_offer")}</button></div>`;
    if (v === "pdf") return `<div class="form"><p class="note">${w.t("offer_pdf_help")}</p><input type="file" id="offer-pdf" accept=".pdf,application/pdf" hidden><button class="btn main" data-act="offer-pdf" ${read}>${w.t(wait ? "reading" : "choose_pdf")}</button></div>`;
    const field = (n, t, attrs) => `<label><span>${t}</span><input name="${n}" ${attrs}></label>`, pick = (n, t, o) => `<label><span>${t}</span><select name="${n}">${o.map(([k, x]) => `<option value="${k}">${x}</option>`).join("")}</select></label>`, number = 'type="number" step="any"';
    const has = this._services(), both = has.electricity && has.gas, types = [["fixed", w.t("type_fixed")], ["indexed", w.t("type_indexed")]], check = (n, t) => `<label class="check"><input type="checkbox" name="${n}"><span>${t}</span></label>`;
    const service = (k, unit) => `${pick(`${k}_type`, w.t(`type_${k}`), types)}${field(`${k}_price`, w.t("price_or_spread", { unit: `${w.symbol}/${unit}` }), number)}${field(`${k}_fee`, w.t(`monthly_fee_${k}`, { unit: w.symbol }), `${number} min="0"`)}`;
    return `<form id="offer-form">${field("supplier", w.t("supplier"), "")}${field("name", w.t("offer_name"), "required")}${both ? pick("supply", w.t("supply"), [["both", w.t("both")], ["electricity", w.t("only_electricity")], ["gas", w.t("only_gas")]]) : ""}${field("duration", w.t("duration"), 'type="number" min="1" max="120" value="12"')}
      ${has.electricity || !has.gas ? `${service("electricity", "kWh")}${field("losses", w.t("losses"), `${number} min="0" max="50"`)}` : ""}${has.gas ? service("gas", this.gasUnit) : ""}${check("tax_included", w.t("tax_included"))}${check("all_in", w.t("network_included"))}<button class="btn main" ${off}>${w.t(wait ? "saving" : "save_offer")}</button></form>`;
  }

  /* ---- bills ---- */
  vBills() {
    const s = this._shared.summary, w = this._words, busy = this._shared.busy, v = this._view, bills = [...s.bills].reverse(), off = busy ? "disabled" : "";
    const line = (b) => {
      const e = b.electricity, g = b.gas, open = v.open === b.id, due = parseDay(b.due_date), late = due && due > new Date(), services = b.other_services.map((x) => x.name || w.t(x.type)).join(", ");
      return `<article class="bill ${open ? "open" : ""}"><button class="line" data-bill="${esc(b.id)}" aria-expanded="${open}"><span><b>${w.months(b.period_start, b.period_end)}</b><small>${this.a.replaced_bills.includes(b.id) ? w.t("not_counted") : late ? w.t("due_on", { date: w.date(b.due_date) }) : esc(b.supplier || services)}</small></span>${e.total || e.kwh ? `<span class="power"><b>${w.money(e.total, true)}</b><small>${this._kwh(e.kwh)}</small></span>` : "<span></span>"}${g.total || g.quantity ? `<span class="gas"><b>${w.money(g.total, true)}</b><small>${this._gas(g.quantity)}</small></span>` : `<span class="services"><small>${esc(services)}</small></span>`}<span class="sum"><b>${w.money(b.total)}</b></span></button>${open ? this.vBill(b, busy, off) : ""}</article>`;
    };
    const adding = !s.can_change ? "" : `<section class="drop" data-drop><div>${icon("upload")}<div><h2>${w.t("add_a_bill")}</h2><p class="note">${w.t("drop", { name: esc(s.provider_name) })}</p></div></div><input type="file" id="bill-pdf" accept=".pdf,application/pdf" multiple hidden><button class="btn main" data-act="bill-pdf" ${busy || !s.can_read ? "disabled" : ""}>${this._shared.progress ? w.t("reading_n", this._shared.progress) : w.t(busy === "upload" ? "reading" : "choose_pdfs")}</button></section>`;
    return `${this.vNotices()}${this.vDuplicates("bill")}${adding}
      <section class="gap"><div class="head"><h2>${w.plural("bills_count", bills.length)}</h2>${s.archived_pdfs && s.can_read && s.can_change ? (v.confirm === "all" ? `<div class="acts"><button class="btn" data-act="reread-all" ${off}>${w.plural("yes_reread", s.archived_pdfs)}</button><button class="btn" data-ask="">${w.t("cancel")}</button></div>` : `<button class="link" data-ask="all" ${off}>${w.t(busy === "reread:all" ? "reading" : "reread_all")}</button>`) : ""}</div>
      ${bills.map(line).join("") || `<p class="note">${w.t("no_bills")}</p>`}</section>`;
  }
  vBill(b, busy, off) {
    const w = this._words, e = b.electricity, g = b.gas, v = this._view, d = (key, x) => (x === null || x === "" ? "" : `<div><dt>${w.t(key)}</dt><dd>${x}</dd></div>`), money = (x) => (x ? w.money(x) : null), price = (x, unit) => (x ? w.price(x, unit) : null), date = (x) => (x ? w.date(x, "short") : null);
    const common = (x, unit) => `${d("offer", x.offer_name || x.offer_expiry ? esc(x.offer_expiry ? w.t("until", { offer: x.offer_name || "–", date: w.date(x.offer_expiry, "short") }) : x.offer_name) : null)}${d("price_all_in", price(x.all_in_price, unit))}${d("price_energy", price(x.energy_price ?? x.consumption_price, unit))}${d("market_average", price(x.market_price_average, unit))}${d("fixed_costs", money(x.fixed_cost + (x.capacity_cost || 0)))}${d("taxes", money(x.taxes))}`;
    const bands = Object.entries(e.bands).map(([n, kwh]) => `<div><dt>${esc(n)}</dt><dd>${this._kwh(kwh)}</dd></div>`).join("");
    const off_by = Math.abs(b.parts_difference) > Math.max(0.05, Math.abs(b.total) * 0.002);
    return `<div class="more">${off_by ? `<p class="notice">${icon("warn")}<span>${w.t("difference", { amount: w.money(Math.abs(b.parts_difference)) })}</span></p>` : ""}<dl>${d("period", `${date(b.period_start)} – ${date(b.period_end)}`)}${d("supplier", esc(b.supplier))}${d("invoice", esc(b.invoice_number))}${d("issued", date(b.issue_date))}${d("due", date(b.due_date))}${b.fees.map((x) => `<div><dt>${esc(x.name || w.t("fee"))}</dt><dd>${w.money(x.amount)}</dd></div>`).join("")}${d("other", money(b.other_charges))}</dl>
      ${e.total || e.kwh ? `<h3 class="power">${w.t("electricity")}</h3><dl>${common(e, "kWh")}${bands}</dl>` : ""}${g.total || g.quantity ? `<h3 class="gas">${w.t("gas")}</h3><dl>${common(g, this.gasUnit)}${d("estimated", g.estimated_quantity ? this._gas(g.estimated_quantity) : null)}${d("printed", g.printed_quantity ? w.number(g.printed_quantity, 0, esc(g.printed_unit)) : null)}</dl>` : ""}
      ${b.other_services.length ? `<h3>${w.t("other_services")}</h3><dl>${b.other_services.map((x) => `<div><dt>${esc(x.name || w.t(x.type))}</dt><dd>${w.money(x.total)}${x.quantity ? `, ${w.number(x.quantity, 0, esc(x.unit))}` : ""}</dd></div>`).join("")}</dl>` : ""}
      ${b.notes ? `<p class="note">${esc(b.notes)}</p>` : ""}<div class="acts">${!this._shared.summary.can_change ? "" : `${b.has_pdf && this._shared.summary.can_read ? `<button class="btn" data-reread="${esc(b.id)}" ${off}>${w.t(busy === `reread:${b.id}` ? "reading" : "reread")}</button>` : ""}${v.confirm === b.id ? `<button class="btn danger" data-billdel="${esc(b.id)}" ${off}>${w.t("yes_delete_bill")}</button><button class="btn" data-ask="">${w.t("cancel")}</button>` : `<button class="link" data-ask="${esc(b.id)}">${w.t("remove")}</button>`}`}</div></div>`;
  }

  /* ---- summary for other dashboards ---- */
  vCompact() {
    const w = this._words, n = this.a.next_bill, r = this.a.rolling_12m, c = this.a.contract, path = this._config.navigation_path;
    const head = `<div class="head"><h2>${w.t("title")}</h2>${path ? `<button class="link" data-act="dashboard">${w.t("open")}</button>` : ""}</div>`;
    if (!n.period_start) return `<section>${head}<p class="note">${w.t("first_bill")}</p><button class="btn" data-open="bills">${w.t("add_a_bill")}</button></section>`;
    const has = this._services(), parts = [has.electricity && `${w.t("electricity")} ${w.money(n.electricity, true)}`, has.gas && `${w.t("gas").toLowerCase()} ${w.money(n.gas, true)}`].filter(Boolean).join(", ");
    return `<section>${head}<div class="pair"><div class="big"><b>${w.money(n.total, true)}</b><span>${w.t("next_short", { period: w.months(n.period_start, n.period_end) })}</span></div><div class="big"><b>${w.money(r.total, true)}</b><span>${w.plural("last_short", r.months_covered)}</span></div></div>${this.progress(n)}<p class="note">${w.t("compact_line", { day: n.days_elapsed, total: n.total_days })} ${parts}.${c.expired ? ` ${w.t("expired", { date: w.date(c.expiry_date) })}` : ""}</p></section>`;
  }

  /* ---- pop-ups: at the end of body, above the bar of Home Assistant and below its dialogs ---- */
  open(kind) {
    if (this._parent) return this._parent._swap(kind);
    if (this._popup) return;
    const host = document.createElement("div"), card = document.createElement(kind === "solar" ? PLANNER_TAG : CARD_TAG), title = this._words.t(kind);
    if (typeof card.setConfig !== "function") return this._toast(this._words.t("err_planner"), true);
    host.attachShadow({ mode: "open" }).innerHTML = `<style>${CSS_POPUP}</style><div class="veil"></div><i tabindex="0"></i><div class="window" role="dialog" aria-modal="true" aria-label="${title}"><div class="bar"><h1>${title}</h1><button aria-label="${this._words.t("close")}">${icon("close")}</button></div><div class="body"></div></div><i tabindex="0"></i>`;
    card.setAttribute("popup", "");
    if (kind === "solar") card.setConfig({ entry_id: this._entryId });
    else { card._parent = this; card._shared = this._shared; card.setConfig({ ...this._config, mode: "full", section: kind }); }
    card.hass = this._hass;
    const root = host.shadowRoot, close = root.querySelector(".bar button");
    root.querySelector(".body").append(card);
    card.addEventListener("hass-more-info", (e) => { e.stopPropagation(); this.dispatchEvent(new CustomEvent("hass-more-info", { detail: e.detail, bubbles: true, composed: true })); });
    close.onclick = root.querySelector(".veil").onclick = () => this.close();
    root.querySelectorAll("i").forEach((i) => (i.onfocus = () => close.focus()));
    host.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); this.close(); } });
    /* The back button of a phone closes the pop-up instead of leaving the page. */
    if (!history.state?.energyBillsPopup) history.pushState({ ...history.state, energyBillsPopup: true }, "");
    const back = () => { if (!history.state?.energyBillsPopup) this._removePopup(); };
    window.addEventListener("popstate", back);
    this._popup = { host, card, back, from: this._popupFrom || this.shadowRoot.activeElement };
    document.body.append(host);
    close.focus({ preventScroll: true });
  }
  close() { if (!this._popup) return; const mine = history.state?.energyBillsPopup; this._removePopup(); if (mine) history.back(); }
  _swap(kind) { this._popupFrom = this._popup?.from; this._removePopup(); this.open(kind); this._popupFrom = null; }
  _removePopup() {
    const p = this._popup;
    if (!p) return;
    this._popup = null;
    window.removeEventListener("popstate", p.back);
    p.host.remove();
    if (p.from?.isConnected) p.from.focus({ preventScroll: true });
    this._draw();
  }

  /* ---- interaction ---- */
  _listen() {
    const r = this.shadowRoot, s = () => this._shared, v = this._view, q = (x) => r.querySelector(x), json = EnergyBillsCard._json;
    const editSlots = (edit) => { const heating_slots = this._slots().map((x) => ({ ...x })); edit(heating_slots); this._change({ heating_slots }); this._everywhere(); };
    const acts = {
      reload: () => this._load(),
      config: () => { (this._parent || this)._removePopup(); navigate(`/config/integrations/integration/${DOMAIN}`); },
      dashboard: () => navigate(this._config.navigation_path),
      recalculate: () => this._call("recalculate", "recalculate", { method: "POST" }, () => this._words.t("recalculated")),
      reset: () => { if (this._config.section === "simulator") s().offer = null; this._change(NO_CHANGES); this._everywhere(); },
      "slot-add": () => editSlots((l) => l.push({ time: "21:00", temperature: this._heating().average_c })),
      "slot-reset": () => { this._change({ heating_slots: null }); this._everywhere(); },
      "bill-pdf": () => q("#bill-pdf").click(),
      "offer-pdf": () => q("#offer-pdf").click(),
      "offer-text": () => { const field = q("#offer-text"), text = field.value.trim(); if (text.length < 10) return this._toast(this._words.t("offer_short"), true); this._call("offer", "offers", json({ text }), (d) => { field.value = ""; return this._addedOffer(d); }); },
      compare: () => this._call("compare", "offers/compare", json({ wish: q("#wish").value.trim(), changes: s().changes }), () => this._words.t("opinion_ready")),
      "reread-all": () => { v.confirm = null; this._call("reread:all", "reread", { method: "POST" }, (d) => this._words.plural("bills_reread", d.bills.length)); },
    };
    r.addEventListener("click", (ev) => {
      const b = ev.target.closest("button");
      if (!b || b.disabled) return;
      const d = b.dataset;
      if (d.open) return this.open(d.open);
      if (d.act) return acts[d.act]();
      if (d.col) v.sel[d.col] = d.id;
      else if (d.spend) v.spend = d.spend;
      else if (d.usage) v.usage = d.usage;
      else if (d.add) v.add = d.add;
      else if (d.bill) { v.open = v.open === d.bill ? null : d.bill; v.confirm = null; }
      else if (d.ask !== undefined) v.confirm = d.ask || null;
      else if (d.preset) { s().offer = null; this._change({ ...NO_CHANGES, ...this._presets().find((p) => p[0] === d.preset)[2] }); return this._everywhere(); }
      else if (d.temp) { const [i, sign] = d.temp.split(":").map(Number), step = this._words.fahrenheit ? 1 / 1.8 : 0.5; return editSlots((l) => (l[i].temperature = Math.min(28, Math.max(10, l[i].temperature + sign * step)))); }
      else if (d.slotdel) return editSlots((l) => l.splice(+d.slotdel, 1));
      else if (d.which) { s().duplicates.find((x) => x.token === d.token).meter = d.which; return this._everywhere(); }
      else if (d.decide) return this._decide(d.token, d.decide);
      else if (d.try) { s().offer = d.try; this._simulate(); return this.open("simulator"); }
      else if (d.offdel) { v.confirm = null; return this._call("offdel", `offers/${encodeURIComponent(d.offdel)}`, { method: "DELETE" }, () => this._words.t("offer_deleted")); }
      else if (d.billdel) { v.confirm = null; return this._call("billdel", `bills/${encodeURIComponent(d.billdel)}`, { method: "DELETE" }, () => { v.open = null; return this._words.t("bill_deleted"); }); }
      else if (d.reread) return this._call(`reread:${d.reread}`, `reread/${encodeURIComponent(d.reread)}`, { method: "POST" }, () => this._words.plural("bills_reread", 1));
      else return;
      this._draw();
    });
    r.addEventListener("input", (ev) => { const t = ev.target; if (t.dataset.change) { this._change({ [t.dataset.change]: Number(t.value) / Number(t.dataset.scale) }); this._draw(); } });
    r.addEventListener("change", (ev) => {
      const t = ev.target;
      if (t.dataset.change) this._everywhere();
      else if (t.dataset.offer !== undefined) { s().offer = t.value || null; this._simulate(); this._everywhere(); }
      else if (t.dataset.slot && t.value) editSlots((l) => (l[+t.dataset.slot].time = t.value));
      else if (t.id === "bill-pdf" && t.files.length) { this._uploadBills([...t.files]); t.value = ""; }
      else if (t.id === "offer-pdf" && t.files[0]) { const body = new FormData(); body.append("file", t.files[0], t.files[0].name); t.value = ""; this._call("offer", "offers", { method: "POST", body }, (d) => this._addedOffer(d)); }
    });
    r.addEventListener("submit", (ev) => { ev.preventDefault(); const form = ev.target; this._call("offer", "offers", json({ offer: this._formOffer(new FormData(form)) }), (d) => { form.reset(); return this._addedOffer(d); }); });
    const over = (on) => (ev) => { const zone = ev.target.closest?.("[data-drop]"); if (zone) { ev.preventDefault(); zone.classList.toggle("over", on); } };
    r.addEventListener("dragover", over(true));
    r.addEventListener("dragleave", over(false));
    r.addEventListener("drop", (ev) => {
      over(false)(ev);
      if (!ev.target.closest?.("[data-drop]") || !s().summary.can_read || !s().summary.can_change) return;
      const files = [...(ev.dataTransfer?.files || [])].filter((f) => /\.pdf$/i.test(f.name));
      if (files.length) this._uploadBills(files); else this._toast(this._words.t("err_pdf"), true);
    });
  }
  _formOffer(f) {
    const text = (k) => String(f.get(k) || "").trim(), number = (k) => (text(k) ? Number(text(k)) : null), supply = text("supply"), shared = { tax_included: f.has("tax_included"), all_in: f.has("all_in") };
    const terms = (k, extra) => { const type = text(`${k}_type`), price = number(`${k}_price`); return !type || (supply && supply !== "both" && supply !== k) ? null : { ...shared, ...extra, pricing_type: type, [type === "fixed" ? "price" : "spread"]: price, monthly_fee: number(`${k}_fee`) }; };
    return { supplier: text("supplier"), name: text("name"), duration_months: number("duration"), electricity: terms("electricity", { loss_percent: number("losses") }), gas: terms("gas", { unit: this.gasUnit }) };
  }
}

/* ==== Visual editor ==== */

class EnergyBillsCardEditor extends HTMLElement {
  setConfig(config) { this._config = config; this._draw(); }
  set hass(hass) { this._hass = hass; this._draw(); }
  _draw() {
    if (!this._hass || !this._config) return;
    const w = new Words(this._hass), power = { entity: { filter: { domain: "sensor", device_class: "power" } } };
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.addEventListener("value-changed", (ev) => {
        ev.stopPropagation();
        const config = Object.fromEntries(Object.entries({ ...this._config, ...ev.detail.value }).filter(([, v]) => v !== "" && v !== undefined && v !== null));
        this._config = config;
        this.dispatchEvent(new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true }));
      });
      this.append(this._form);
    }
    const labels = { entry_id: "e_entry", mode: "e_mode", navigation_path: "e_path", solar_power: "e_solar", house_power: "e_house", battery_level: "e_battery" };
    this._form.hass = this._hass;
    this._form.data = { mode: "full", ...this._config };
    this._form.computeLabel = (field) => w.t(labels[field.name]);
    this._form.schema = [
      { name: "entry_id", selector: { config_entry: { integration: DOMAIN } } },
      { name: "mode", required: true, selector: { select: { mode: "dropdown", options: [{ value: "full", label: w.t("e_full") }, { value: "compact", label: w.t("e_compact") }] } } },
      ...(this._config.mode === "compact" ? [{ name: "navigation_path", selector: { navigation: {} } }] : [
        { name: "solar_power", selector: power },
        { name: "house_power", selector: power },
        { name: "battery_level", selector: { entity: { filter: { domain: "sensor", device_class: "battery" } } } },
      ]),
    ];
  }
}

const CSS = `
:host{display:block;--ink:var(--primary-text-color,#1c1917);--dim:var(--secondary-text-color,#57534e);--panel:var(--card-background-color,#fff);--line:color-mix(in srgb,var(--ink) 13%,transparent);--wash:color-mix(in srgb,var(--ink) 6%,transparent);
--power:#b45309;--gas:#0369a1;--fees:#78716c;--sun:#4d7c0f;--bat:#7c3aed;--grid:#be3455;--band0:#be3455;--band1:#b45309;--band2:#0f766e;--band3:#1d4ed8;--band4:#7c3aed;--band5:#4d7c0f;--good:#3f6212;--bad:#b91c1c;color:var(--ink);font-family:var(--ha-font-family-body,var(--paper-font-body1_-_font-family,Roboto,system-ui,sans-serif));font-size:15px;line-height:1.4}
:host([dark]){--power:#fbbf24;--gas:#38bdf8;--fees:#a8a29e;--sun:#a3e635;--bat:#a78bfa;--grid:#fb7185;--band0:#fb7185;--band1:#fbbf24;--band2:#2dd4bf;--band3:#60a5fa;--band4:#a78bfa;--band5:#a3e635;--good:#a3e635;--bad:#f87171}
*,*::before,*::after{box-sizing:border-box}
.page{max-width:1080px;margin:0 auto;padding:20px 20px 96px;container-type:inline-size}
.page.compact{padding:0;max-width:none}
button,input,select,textarea{font:inherit;color:inherit}
button{background:none;border:0;padding:0;cursor:pointer;-webkit-tap-highlight-color:transparent}
button:disabled{opacity:.45;cursor:default}
:focus-visible{outline:2px solid var(--gas);outline-offset:2px}
h1,h2,h3,p,ul,dl,dd{margin:0}
h1{font-size:28px;font-weight:600;line-height:1.15}h2{font-size:17px;font-weight:600}h3{font-size:16px;font-weight:600}
.ico{width:22px;height:22px;flex:none;fill:none;stroke:currentColor;stroke-width:1.700;stroke-linecap:round;stroke-linejoin:round}
.power{--c:var(--power)}.gas{--c:var(--gas)}.fees{--c:var(--fees)}.sun{--c:var(--sun)}.bat{--c:var(--bat)}.grid{--c:var(--grid)}.band0{--c:var(--band0)}.band1{--c:var(--band1)}.band2{--c:var(--band2)}.band3{--c:var(--band3)}.band4{--c:var(--band4)}.band5{--c:var(--band5)}.sold{--c:color-mix(in srgb,var(--sun) 35%,var(--panel))}.prev{--c:var(--fees)}.curr{--c:var(--gas)}.rest{--c:transparent}
.good{color:var(--good)}.bad{color:var(--bad)}
header{display:flex;align-items:center;justify-content:space-between;gap:16px 24px;margin-bottom:16px}
.lead p{color:var(--dim);margin-top:2px}
.tools{display:flex;gap:8px}
.tools button{display:flex;align-items:center;gap:9px;height:48px;padding:0 16px 0 13px;border-radius:14px;background:var(--panel);border:1px solid var(--line);font-weight:500;white-space:nowrap}
.tools button:hover{border-color:var(--dim)}
section{background:var(--panel);border-radius:16px;padding:18px 20px;min-width:0}
.two{display:grid;grid-template-columns:1fr 1fr;gap:16px}.two+.two,.gap,section+.two,.two+section{margin-top:16px}
.head{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:10px;min-height:32px}
.notice{display:flex;align-items:center;gap:12px;padding:10px 12px 10px 16px;border-radius:14px;margin-bottom:16px;background:color-mix(in srgb,var(--power) 15%,var(--panel))}
.notice:has(.which){flex-wrap:wrap}.which{flex:1 1 100%;order:1;align-items:center;margin:0 0 0 34px;flex-wrap:wrap}.which~.btn{order:2}.which~.btn:first-of-type{margin-left:34px}.notice span{flex:1 1 220px}.notice .ico{color:var(--power)}.notice.soft{background:var(--panel)}
.big b{font-size:36px;font-weight:600;line-height:1.2;font-variant-numeric:tabular-nums;margin-right:10px;white-space:nowrap}.big span{color:var(--dim)}
.progress{height:8px;border-radius:4px;background:var(--wash);margin:12px 0 8px;overflow:hidden}.progress i{display:block;height:100%;border-radius:4px;background:var(--ink)}
.note{color:var(--dim);font-size:13.500px;text-wrap:pretty}
.link{font-weight:500;color:var(--ink);text-decoration:underline;text-decoration-color:color-mix(in srgb,var(--ink) 35%,transparent);text-underline-offset:4px;padding:8px 0;margin:-8px 0;font-size:14px}
.link:hover{text-decoration-color:currentColor}
.parts{display:flex;gap:12px 28px;flex-wrap:wrap;border-top:1px solid var(--line);margin-top:14px;padding-top:14px}
.part span{color:var(--dim)}.part span::before,.legend span::before{content:"";display:inline-block;width:10px;height:10px;border-radius:3px;background:var(--c);margin-right:7px}
.part b{display:block;font-size:21px;font-weight:600;font-variant-numeric:tabular-nums}.part small{color:var(--dim);font-size:13.500px}
.split{display:flex;gap:3px;height:14px;margin:12px 0 6px}.split i{background:var(--c);border-radius:4px;min-width:3px}
.row{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:12px 0;border-top:1px solid var(--line)}
h2+.row,.split+.row,.facts+.row{border-top:0}.row.wide{display:block}
.txt{min-width:0}.txt b{font-weight:500}.txt span,.help{display:block;color:var(--dim);font-size:13.500px;text-wrap:pretty}
.ctl{font-variant-numeric:tabular-nums;white-space:nowrap}.ctl b{font-weight:600}.wide .ctl{margin-top:10px;white-space:normal}
.facts{display:flex;gap:12px 32px;flex-wrap:wrap;padding:12px 0}.facts span{display:block;color:var(--dim);font-size:13.500px}.facts b{font-size:21px;font-weight:600;font-variant-numeric:tabular-nums}
.hbar{display:grid;grid-template-columns:minmax(0,1.300fr) 1fr auto;gap:14px;align-items:center;min-height:46px;padding:5px 0;border-top:1px solid var(--line)}
h2+.hbar,.yhead+.hbar{border-top:0}.hbar+.note,.two+.note{margin-top:12px}.hbar small{display:block;color:var(--dim);font-size:13px}.hbar i{height:8px;border-radius:4px;background:var(--wash);overflow:hidden}.hbar u{display:block;height:100%;border-radius:4px;background:var(--c)}.hbar b{min-width:84px;text-align:right;font-weight:600;font-variant-numeric:tabular-nums;white-space:nowrap}
.yoy{display:grid;grid-template-columns:1fr 1fr;gap:20px 32px}.yhead{display:flex;justify-content:space-between;gap:12px}.yhead b{font-weight:600}
.seg{display:flex;background:var(--wash);border-radius:12px;padding:3px}
.seg button{min-height:38px;padding:4px 14px;border-radius:9px;color:var(--dim)}
.seg [aria-checked=true]{background:var(--panel);color:var(--ink);font-weight:600;box-shadow:0 1px 3px rgb(0 0 0/.22)}
:host([dark]) .seg [aria-checked=true]{background:color-mix(in srgb,var(--ink) 20%,var(--panel))}
.legend{display:flex;flex-wrap:wrap;gap:4px 18px;font-size:13.500px;color:var(--dim)}
.legend .future::before{background:repeating-linear-gradient(135deg,var(--dim) 0 2px,transparent 2px 4px)}.legend .line::before{height:2px;width:16px;vertical-align:4px;background:var(--ink)}
.chart{display:grid;grid-template-columns:auto minmax(0,1fr);gap:0 10px;margin-top:14px}
.axis{position:relative;height:var(--h);min-width:38px}.axis span{position:absolute;right:0;transform:translateY(50%);font-size:12.500px;color:var(--dim);font-variant-numeric:tabular-nums;white-space:nowrap}
.cols{display:flex;gap:clamp(2px,.6cqw,8px);height:calc(var(--h) + 42px);background:repeating-linear-gradient(to top,var(--line) 0 1px,transparent 1px calc(var(--h)/var(--lines))) 0 0/100% var(--h) no-repeat;border-top:1px solid var(--line)}
.cols button{flex:1;min-width:0;display:flex;flex-direction:column;position:relative}
.stack{position:relative;height:var(--h);display:flex;flex-direction:column-reverse;gap:2px;border-radius:6px 6px 0 0;padding:0 8%}
.stack i{background:var(--c);border-radius:3px;min-height:2px}
.faint .stack i{background:repeating-linear-gradient(135deg,var(--c) 0 3px,color-mix(in srgb,var(--c) 45%,var(--panel)) 3px 6px)}
.stack u{position:absolute;left:0;right:0;height:2px;background:var(--ink);z-index:1}
.cols button:hover .stack,.cols [aria-pressed=true] .stack{background:var(--wash)}
.cols small{font-size:12px;line-height:1.25;text-align:center;color:var(--dim);padding-top:6px;white-space:pre;align-self:center;font-variant-numeric:tabular-nums}
.cols [aria-pressed=true] small{color:var(--ink);font-weight:600}
.cols .first::before{content:"";position:absolute;left:-3px;top:0;height:var(--h);border-left:1px dashed var(--dim)}
.detail{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-top:12px;padding-top:14px;border-top:1px solid var(--line)}
.detail b{display:block;font-size:19px;font-weight:600;font-variant-numeric:tabular-nums}.detail [class] b{color:var(--c)}.detail span{color:var(--dim);font-size:13.500px}
.btn{min-height:44px;padding:0 16px;border-radius:12px;background:var(--wash);font-weight:500}.btn:not(:disabled):hover{background:color-mix(in srgb,var(--ink) 12%,transparent)}
.btn.main{background:var(--ink);color:var(--panel)}.btn.main:not(:disabled):hover{background:color-mix(in srgb,var(--ink) 85%,var(--panel))}.btn.danger{background:var(--bad);color:var(--panel)}
.acts{display:flex;flex-wrap:wrap;align-items:center;gap:10px 16px;margin-top:12px}.head .acts{margin:0}
.result{position:sticky;top:0;z-index:3;display:flex;align-items:center;gap:8px 40px;flex-wrap:wrap;background:var(--primary-background-color,var(--panel));padding:8px 0 12px}.result .btn{margin-left:auto}.result .bad b,.result .good b{color:inherit}
.chips{display:flex;gap:8px;overflow-x:auto;scrollbar-width:none;margin-bottom:16px}.chips::-webkit-scrollbar{display:none}
.chips button{flex:none;min-height:42px;padding:0 16px;border-radius:21px;border:1px solid var(--line);background:var(--panel)}.chips [aria-pressed=true]{border-color:var(--ink);box-shadow:inset 0 0 0 1px var(--ink)}
.slide{display:flex;justify-content:space-between;gap:12px}.slide b{font-weight:500}.slide output{font-weight:600;font-variant-numeric:tabular-nums;white-space:nowrap}
input[type=range]{-webkit-appearance:none;appearance:none;width:100%;height:34px;margin:2px 0 0;background:none;cursor:pointer;display:block}
input[type=range]::-webkit-slider-runnable-track{height:6px;border-radius:3px;background:linear-gradient(90deg,var(--line) var(--a),var(--ink) var(--a) var(--b),var(--line) var(--b))}
input[type=range]::-moz-range-track{height:6px;border-radius:3px;background:linear-gradient(90deg,var(--line) var(--a),var(--ink) var(--a) var(--b),var(--line) var(--b))}
input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:26px;height:26px;margin-top:-10px;border-radius:50%;background:#fff;border:1px solid rgb(0 0 0/.2);box-shadow:0 1px 4px rgb(0 0 0/.35)}
input[type=range]::-moz-range-thumb{width:24px;height:24px;border-radius:50%;background:#fff;border:1px solid rgb(0 0 0/.2);box-shadow:0 1px 4px rgb(0 0 0/.35)}
select,textarea,input:not([type]),input[type=number],input[type=time]{width:100%;min-height:46px;border-radius:12px;border:1px solid var(--line);padding:0 12px;background:color-mix(in srgb,var(--ink) 4%,var(--panel));color-scheme:light}textarea{padding:11px 12px;resize:vertical;display:block}
:host([dark]) :is(select,textarea,input){color-scheme:dark}option{background:var(--panel);color:var(--ink)}
input[type=time]{width:auto}
.slot{display:flex;align-items:center;gap:14px;padding:7px 0}.step{display:inline-flex;align-items:center;background:var(--wash);border-radius:12px}.step button{width:44px;height:44px;font-size:21px}.step output{min-width:52px;text-align:center;font-weight:600;font-variant-numeric:tabular-nums}
details{border-top:1px solid var(--line)}summary{cursor:pointer;min-height:46px;display:flex;align-items:center;list-style:none;font-weight:500}summary::-webkit-details-marker{display:none}
summary::after{content:"";width:8px;height:8px;border:solid var(--dim);border-width:0 2px 2px 0;transform:rotate(45deg);margin:-4px 4px 0 auto}details[open] summary::after{transform:rotate(-135deg);margin-top:4px}
article{border-top:1px solid var(--line);padding:16px 0}article.mine{border-top:0}
article .top{display:flex;justify-content:space-between;gap:16px}article p{color:var(--dim);font-size:14px;text-wrap:pretty}article em{font-style:normal;font-size:13px;font-weight:500;color:var(--good);margin-left:6px}
.sum{text-align:right;white-space:nowrap}.sum b{font-size:21px;font-weight:600;font-variant-numeric:tabular-nums}.sum span{display:block;color:var(--dim);font-size:13.500px}
.track .split{margin:10px 0 8px}.foot{display:flex;justify-content:space-between;gap:12px;color:var(--dim);font-size:14px}.foot b{font-weight:600}
.form{display:grid;gap:12px;justify-items:start}form{display:grid;grid-template-columns:1fr 1fr;gap:12px 14px;align-items:end}label span{display:block;color:var(--dim);font-size:13.500px;margin-bottom:4px}label.check{display:flex;gap:10px;align-items:center;min-height:46px}label.check span{margin:0}label.check input{width:22px;height:22px;flex:none;accent-color:var(--gas)}
.ctl textarea+.btn{margin-top:12px}.verdict{border-top:1px solid var(--line);padding-top:14px;margin-top:4px}.verdict p,.verdict ul{margin:8px 0}.verdict ul{padding-left:20px}
.drop{display:flex;align-items:center;justify-content:space-between;gap:16px;border:2px dashed var(--line)}.drop>div{display:flex;gap:14px;align-items:center}.drop.over{border-color:var(--gas);background:color-mix(in srgb,var(--gas) 10%,var(--panel))}
.bill{padding:0}.head+.bill{border-top:0}.line{display:grid;grid-template-columns:1.600fr 1fr 1fr 1fr;gap:12px;align-items:center;width:100%;text-align:left;padding:12px 8px;border-radius:10px}.line:hover,.open .line{background:var(--wash)}
.line b{font-weight:600;font-variant-numeric:tabular-nums}.line small{display:block;color:var(--dim);font-size:13.500px}.line .power b,.line .gas b{color:var(--c)}.line .sum b{font-size:17px}
.more{padding:6px 8px 18px}.more h3{color:var(--c);margin-top:14px}.more dl{display:grid;grid-template-columns:repeat(auto-fill,minmax(145px,1fr));gap:10px 20px;margin-top:8px}.more dt{color:var(--dim);font-size:13.500px}.more dd{font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
.pair{display:flex;flex-wrap:wrap;gap:8px 32px}.pair .big b{display:block;font-size:28px}
.empty{text-align:center;padding:48px 20px;color:var(--dim)}.empty .btn{margin-top:14px;color:var(--ink)}
.toast{position:fixed;left:50%;bottom:calc(24px + env(safe-area-inset-bottom));transform:translateX(-50%);width:max-content;max-width:calc(100vw - 32px);padding:14px 20px;border-radius:14px;background:#1c1917;color:#fafaf9;box-shadow:0 6px 24px rgb(0 0 0/.35);z-index:9}
:host([dark]) .toast{background:#f5f5f4;color:#1c1917}.toast[hidden]{display:none}:host .toast.error{background:#991b1b;color:#fff}
:host([popup]) .page{padding-top:4px}
@container (max-width:860px){header{display:block}.tools{display:grid;grid-template-columns:repeat(4,1fr);margin-top:14px}.tools button{justify-content:center;padding:0 8px}}
@container (max-width:760px){
  .two,.yoy{grid-template-columns:minmax(0,1fr)}section{padding:16px 14px}
  .cols small{font-size:11.500px}.cols small.skip{visibility:hidden;width:0}
  .detail{grid-template-columns:1fr 1fr}.notice{flex-wrap:wrap}.notice .btn{margin-left:34px}
}
@container (max-width:520px){
  .tools button{flex-direction:column;gap:3px;height:62px;font-size:12.500px;padding:0 2px}.head:has(.seg){flex-wrap:wrap}.head .seg{width:100%}.seg button{flex:1;padding:4px 6px}
  .big b{font-size:32px}.result{gap:0 24px}.result .big b{display:block;font-size:25px}.result .big span{font-size:13px}
  .hbar{grid-template-columns:minmax(0,1.500fr) .7fr auto;gap:10px}.hbar b{min-width:70px}
  form{grid-template-columns:1fr}.drop{display:block}.drop .btn{margin-top:14px;width:100%}
  .line{grid-template-columns:1fr auto;gap:2px 12px;padding:12px 4px}.line>:nth-child(2),.line>:nth-child(3){display:none}article .top{gap:10px}
  .axis{min-width:0}.axis span{position:static;display:none}.chart{grid-template-columns:0 minmax(0,1fr);gap:0}
}
@media (max-width:600px){.page:not(.compact){padding:14px 10px 96px}}
`;
const CSS_POPUP = `
:host{position:fixed;inset:0;z-index:6;display:grid;place-items:center;color:var(--primary-text-color,#1c1917);font-family:var(--ha-font-family-body,var(--paper-font-body1_-_font-family,Roboto,system-ui,sans-serif))}
*{box-sizing:border-box}
.veil{position:absolute;inset:0;background:rgb(0 0 0/.55);animation:fade .16s}
.window{position:relative;display:flex;flex-direction:column;width:min(1120px,100vw - 48px);height:min(940px,100vh - 48px);height:min(940px,100dvh - 48px);background:var(--primary-background-color,#fff);border-radius:20px;overflow:hidden;box-shadow:0 16px 60px rgb(0 0 0/.45);animation:fade .16s}
.bar{display:flex;align-items:center;justify-content:space-between;padding:10px 12px 0 24px;flex:none}
h1{margin:0;font-size:22px;font-weight:600}
button{width:48px;height:48px;border:0;border-radius:50%;background:none;color:inherit;cursor:pointer;display:grid;place-items:center}
button:hover{background:color-mix(in srgb,currentColor 9%,transparent)}button:focus-visible{outline:2px solid currentColor;outline-offset:-4px}
.ico{width:24px;height:24px;fill:none;stroke:currentColor;stroke-width:1.800;stroke-linecap:round}
.body{flex:1;overflow-y:auto;overscroll-behavior:contain;min-height:0}
@keyframes fade{from{opacity:0}}
@media (max-width:700px){.window{width:100vw;height:100vh;height:100dvh;border-radius:0;padding-top:env(safe-area-inset-top)}.bar{padding:4px 4px 0 14px}}
@media (prefers-reduced-motion:reduce){.veil,.window{animation:none}}
`;

/* ==== Registration ==== */

/*
 * The frontend replaces window.customElements with a polyfill while it starts: elements defined
 * before that are lost, so they are defined again on the new registry.
 */
function define() {
  for (const [tag, element] of [[CARD_TAG, EnergyBillsCard], [EDITOR_TAG, EnergyBillsCardEditor]]) {
    try {
      if (!customElements.get(tag)) customElements.define(tag, element);
    } catch (err) {
      console.warn(`${tag}: cannot define the element`, err);
    }
  }
}
define();
customElements.whenDefined("home-assistant").then(define);
for (const delay of [100, 500, 1000, 5000, 15000]) setTimeout(define, delay);

window.customCards = window.customCards || [];
if (!window.customCards.some((card) => card.type === CARD_TAG)) {
  const words = new Words({ language: document.documentElement.lang || navigator.language });
  window.customCards.push({ type: CARD_TAG, name: words.t("card_name"), description: words.t("card_description"), preview: false, documentationURL: "https://github.com/dnviti/ha-energy-bills" });
}
