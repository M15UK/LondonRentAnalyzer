// Location picker for the input page: a map you can tap, a postcode search, and the borough
// set from the chosen point so the location and the borough always agree.
const LONDON_CENTRE = [51.5074, -0.1278];
// The same latitude and longitude ranges the API accepts
const LONDON_LIMITS = [[51.2, -0.6], [51.8, 0.4]];
const POSTCODES_API = "https://api.postcodes.io/postcodes";
const LOOKUP_RADIUS_METRES = 2000; // the widest search postcodes.io allows
const UK_POSTCODE = /^[A-Za-z0-9 ]{2,8}$/;

function roundCoordinate(value) {
  return Math.round(value * 1000) / 1000; // about 100 m, the same rounding the API applies
}

async function lookupPostcodes(url) {
  let response;
  try {
    response = await fetch(url);
  } catch {
    throw new Error("Could not reach the postcode service. Check your internet connection, or enter coordinates instead.");
  }
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`The postcode lookup failed (${response.status}). Please try again.`);
  const body = await response.json();
  return body.result;
}

function setupLocationPicker(form, boroughs) {
  const status = document.getElementById("map-status");
  const mapBox = document.getElementById("map");
  if (typeof L === "undefined") {
    // The map library loads from the internet; without it the coordinate boxes still work
    mapBox.hidden = true;
    document.getElementById("coordinates").open = true;
    status.textContent = "The map could not load. You can still choose a borough or enter coordinates.";
    return;
  }

  const limits = L.latLngBounds(LONDON_LIMITS);
  const map = L.map(mapBox, { maxBounds: limits, minZoom: 9 }).setView(LONDON_CENTRE, 10);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 18,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(map);

  let marker = null;
  let latestRequest = 0; // ignores slow answers that arrive after a newer tap

  function placePin(lat, lon) {
    const point = [roundCoordinate(lat), roundCoordinate(lon)];
    if (marker) {
      marker.setLatLng(point);
    } else {
      marker = L.marker(point, { draggable: true, title: "Your listing" }).addTo(map);
      marker.on("dragend", () => {
        const moved = marker.getLatLng();
        choosePoint(moved.lat, moved.lng);
      });
    }
    form.latitude.value = point[0];
    form.longitude.value = point[1];
  }

  function removePin() {
    if (marker) map.removeLayer(marker);
    marker = null;
    form.latitude.value = "";
    form.longitude.value = "";
  }

  function outsideLondon(place) {
    removePin();
    status.textContent = `${place} is outside the 33 London boroughs the model knows. Please choose a place in London.`;
  }

  async function choosePoint(lat, lon) {
    if (!limits.contains([lat, lon])) {
      removePin(); // a pin dragged out of London must not leave the old coordinates behind
      status.textContent = "Please choose a point inside London.";
      return;
    }
    placePin(lat, lon);
    const request = ++latestRequest;
    status.textContent = "Finding the borough...";
    try {
      const places = await lookupPostcodes(
        `${POSTCODES_API}?lat=${lat}&lon=${lon}&radius=${LOOKUP_RADIUS_METRES}&limit=1`);
      if (request !== latestRequest) return;
      const place = places && places[0];
      if (!place) {
        status.textContent = "There is no postcode near this point. Please check the borough below.";
      } else if (!boroughs.includes(place.admin_district)) {
        outsideLondon(place.admin_district);
      } else {
        form.borough.value = place.admin_district;
        status.textContent = `Pin placed near ${place.postcode}, in ${place.admin_district}.`;
      }
    } catch (error) {
      if (request === latestRequest) status.textContent = `${error.message} Please check the borough below.`;
    }
  }

  async function findPostcode() {
    const postcode = form.postcode.value.trim();
    if (!UK_POSTCODE.test(postcode)) {
      status.textContent = "Please enter a UK postcode, for example SW18 1DE.";
      return;
    }
    const request = ++latestRequest;
    status.textContent = "Searching...";
    try {
      const place = await lookupPostcodes(`${POSTCODES_API}/${encodeURIComponent(postcode)}`);
      if (request !== latestRequest) return;
      if (!place || place.latitude === null) {
        status.textContent = "We could not find that postcode. Please check it and try again.";
      } else if (!boroughs.includes(place.admin_district)
                 || !limits.contains([place.latitude, place.longitude])) {
        outsideLondon(`${place.postcode} (${place.admin_district})`);
      } else {
        placePin(place.latitude, place.longitude);
        form.borough.value = place.admin_district;
        map.setView(marker.getLatLng(), 15);
        status.textContent = `Found ${place.postcode}, in ${place.admin_district}.`;
      }
    } catch (error) {
      if (request === latestRequest) status.textContent = error.message;
    }
  }

  map.on("click", (event) => choosePoint(event.latlng.lat, event.latlng.lng));
  document.getElementById("find-postcode").addEventListener("click", findPostcode);
  form.postcode.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault(); // search instead of sending the whole form
      findPostcode();
    }
  });
  form.borough.addEventListener("change", () => {
    latestRequest++; // a lookup still loading must not undo the user's own choice
    if (!marker) return;
    removePin();
    status.textContent = "The pin was removed because you changed the borough. Tap the map to place it again.";
  });
  for (const input of [form.latitude, form.longitude]) {
    input.addEventListener("change", () => {
      const lat = Number(form.latitude.value);
      const lon = Number(form.longitude.value);
      if (form.latitude.value && form.longitude.value && limits.contains([lat, lon])) {
        choosePoint(lat, lon);
        map.setView([lat, lon], 14);
      }
    });
  }
}
