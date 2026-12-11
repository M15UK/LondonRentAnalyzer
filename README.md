# London Rental Market Analyzer

[![Tests](https://github.com/M15UK/LondonRentAnalyzer/actions/workflows/test.yml/badge.svg)](https://github.com/M15UK/LondonRentAnalyzer/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Live site: https://londonrentanalyzer.onrender.com**

**A web app that tells you if a London short let is priced fairly.**

You describe a listing in London, and a machine learning model trained on 57,863 real listings
estimates its market price per night. The app then tells you if your own price is under, fair or
over the market, and how sure it is. I built it as university coursework, using public data only.

## What it does

* **Price check:** compares your nightly price with a fair range for similar listings.
  * Find your listing by typing a postcode or tapping a map
  * One of three results: under priced, fairly priced or over priced
  * Shows the market estimate, the fair range and how far your price is from it
  * Warns you when the estimate is less reliable, for example for shared rooms
* **Market view:** shows the median price per night in your borough.
* **Market tracker:** checks for new London data once a day and keeps a price history for every borough.
* **Your history:** every check is saved to your account, and only you can see it.
* **Save or share:** make a PDF of your result, then save it, email it or send it to other apps.
* **Dark mode:** follows your device, or switch it with the button in the header.

## Results

Each model was tuned and tested with five fold cross validation on 46,290 listings:

| Model | Average error per night | Variation explained (R², log price) |
| :-- | :-- | :-- |
| Simple average (baseline) | £117.30 | 0.00 |
| Ridge regression | £64.15 | 0.71 |
| Random Forest | £55.12 | 0.78 |
| Gradient Boosting | £53.42 | 0.79 |
| **Improved Gradient Boosting (used in the app)** | **£52.30** | **0.80** |

The improved model also knows the exact location and what the nearest similar listings charge.
On 11,573 listings it never saw during training, it was off by £52.10 a night on average, and its
typical error was 17.5%.

## How it works

1. I cleaned the September 2026 London snapshot from Inside Airbnb, going from 91,954 listings to
   57,863. I removed inactive listings, copies, extreme prices and personal data.
2. I compared three models, tuned each one and kept the most accurate.
3. When you check a listing, the app describes it in exactly the same way as the training data and
   asks the model for a price.
4. Business rules turn that price into a verdict. A price from 17.2% below to 17.7% above the
   estimate counts as fair, because that is the middle half of the model's own errors.

Passwords are never stored as plain text, every request is checked before it reaches the model,
and five wrong passwords from the same device lock that account for 15 minutes. The pages also use
a strict security policy and were checked for colour contrast, labels and screen reader support.

## Built with

Python · pandas · `scikit-learn` · FastAPI · SQLite · HTML and JavaScript · Leaflet and OpenStreetMap · pytest · GitHub Actions

## Run it on your computer

You need Python 3.12.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt     # installs the exact versions used
uvicorn app.main:create_app --factory --port 8790    # then open http://localhost:8790
pytest                              # runs the 64 tests
python scripts/update_market.py     # the daily market tracker, for example from cron
```

The trained model and the cleaned data are included, so the app works straight away. To rerun the
notebooks from scratch, first download the raw snapshot:

```bash
curl -o data/raw/listings.csv.gz https://data.insideairbnb.com/united-kingdom/england/london/2026-09-17/data/listings.csv.gz
shasum -a 256 -c data/raw/SHA256SUMS   # checks it is the same file I used
```

Then run the two notebooks in the `notebooks` folder in order.

## Data

* **Original:** [Inside Airbnb London, 17 September 2026](https://data.insideairbnb.com/united-kingdom/england/london/2026-09-17/data/listings.csv.gz)
* **Processed:** [the cleaned listings](data/processed/london_listings_clean.csv), with the
  [training](data/processed/train.csv) and [test](data/processed/test.csv) split

## Limits

* The data is Airbnb short lets priced per night, not long term monthly rents.
* Prices are what hosts ask, not what guests actually paid.
* The model estimates slightly too high for the cheapest listings and too low for the most expensive ones.
* Only 80 shared rooms were left after cleaning, so their estimates are the least reliable.
* Accuracy varies by area, from a typical error of 15.4% in Kingston upon Thames to 23.5% in Merton.
* It is a guide based on similar listings, not financial advice.
* The map and the postcode search need an internet connection.
* The live site runs on Render's free plan, so its database is wiped when the server restarts, and you may need to create your account again.

## Credits

* [Inside Airbnb](https://insideairbnb.com) (CC BY 4.0 license) for the London listings data.
* [OpenStreetMap](https://www.openstreetmap.org/copyright) (ODbL) and [Leaflet](https://leafletjs.com) (BSD 2 clause license) for the map.
* [postcodes.io](https://postcodes.io) for the free postcode lookup.
* Not connected to Airbnb.

## License

Code: [MIT](LICENSE). The data comes from Inside Airbnb under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
