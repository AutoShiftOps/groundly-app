import test from "node:test";
import assert from "node:assert/strict";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import {
  buildPlaceSearchUrl,
  placeDescription,
  PlaceCombobox,
  type Place,
} from "../components/workspace/PlaceCombobox";

const place: Place = {
  id: "paris-fr",
  label: "Paris, France",
  type: "city",
  country: "France",
  country_code: "FR",
  admin1_code: null,
};

test("buildPlaceSearchUrl encodes query and sets the requested limit", () => {
  assert.equal(
    buildPlaceSearchUrl("https://api.example.test/places/search", "São Paulo & Rio"),
    "https://api.example.test/places/search?q=S%C3%A3o%20Paulo%20%26%20Rio&limit=8",
  );
  assert.equal(
    buildPlaceSearchUrl("https://api.example.test/root/api/places", "Paris"),
    "https://api.example.test/root/api/places?q=Paris&limit=8",
  );
});

test("placeDescription includes the capitalized type and country", () => {
  assert.equal(placeDescription(place), "City · France");
  assert.equal(placeDescription({ ...place, type: "global", country: null }), "Global");
});

test("SSR hides the unselected-place alert while the user is still typing", () => {
  const html = renderToStaticMarkup(
    React.createElement(PlaceCombobox, {
      value: "Par",
      selectedPlaceId: null,
      searchEndpoint: "https://api.example.test/places/search",
      onChangeText: () => {},
      onSelectPlace: () => {},
    }),
  );
  assert.match(html, /role="combobox"/);
  assert.doesNotMatch(html, /role="alert"/);
});

test("SSR exposes the unselected-place alert after a submit attempt", () => {
  const html = renderToStaticMarkup(
    React.createElement(PlaceCombobox, {
      value: "Par",
      selectedPlaceId: null,
      searchEndpoint: "https://api.example.test/places/search",
      showSelectionError: true,
      onChangeText: () => {},
      onSelectPlace: () => {},
    }),
  );
  assert.match(html, /role="combobox"/);
  assert.match(html, /aria-autocomplete="list"/);
  assert.match(html, /aria-expanded="false"/);
  assert.match(html, /aria-controls=/);
  assert.match(html, /role="alert"/);
  assert.match(html, /Choose a suggested place or leave the field blank for a global scan\./);
  assert.match(html, /w-full min-w-0/);
});

test("selected place suppresses the unselected-place alert", () => {
  const html = renderToStaticMarkup(
    React.createElement(PlaceCombobox, {
      value: "Paris, France",
      selectedPlaceId: "paris-fr",
      searchEndpoint: "https://api.example.test/places/search",
      onChangeText: () => {},
      onSelectPlace: () => {},
    }),
  );
  assert.doesNotMatch(html, /Choose a suggested place or leave the field blank/);
});
