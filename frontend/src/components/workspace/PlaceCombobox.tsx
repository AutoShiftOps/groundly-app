import { useEffect, useId, useRef, useState } from "react";
import { ChevronDown, MapPin, Search } from "lucide-react";

export interface Place {
  id: string;
  label: string;
  type: "city" | "region" | "country" | "global";
  country: string | null;
  country_code: string | null;
  admin1_code: string | null;
}

export interface PlaceComboboxProps {
  value: string;
  selectedPlaceId: string | null;
  searchEndpoint: string;
  disabled?: boolean;
  showSelectionError?: boolean;
  onChangeText: (text: string) => void;
  onSelectPlace: (place: Place | null) => void;
}

export function buildPlaceSearchUrl(searchEndpoint: string, text: string): string {
  return `${searchEndpoint}?q=${encodeURIComponent(text)}&limit=8`;
}

export function placeDescription(place: Place): string {
  const type = place.type.charAt(0).toUpperCase() + place.type.slice(1);
  return [type, place.country].filter(Boolean).join(" · ");
}

export function PlaceCombobox({
  value,
  selectedPlaceId,
  searchEndpoint,
  disabled = false,
  showSelectionError = false,
  onChangeText,
  onSelectPlace,
}: PlaceComboboxProps) {
  const id = useId();
  const listboxId = `${id}-places`;
  const [places, setPlaces] = useState<Place[]>([]);
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const [loading, setLoading] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const query = value.trim();
    if (query.length < 2 || selectedPlaceId) {
      setPlaces([]);
      setLoading(false);
      return;
    }

    const controller = new AbortController();
    setLoading(true);
    const timer = window.setTimeout(async () => {
      try {
        const response = await fetch(buildPlaceSearchUrl(searchEndpoint, query), {
          signal: controller.signal,
        });
        if (!response.ok) throw new Error(`Place search failed (${response.status})`);
        const data: unknown = await response.json();
        const results = Array.isArray(data)
          ? data
          : data && typeof data === "object" && "places" in data && Array.isArray(data.places)
            ? data.places
            : [];
        setPlaces(results as Place[]);
        setActiveIndex(-1);
        setOpen(true);
      } catch (error) {
        if (!(error instanceof DOMException && error.name === "AbortError")) {
          setPlaces([]);
          setOpen(false);
        }
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }, 200);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [value, selectedPlaceId, searchEndpoint]);

  const choose = (place: Place) => {
    onChangeText(place.label);
    onSelectPlace(place);
    setPlaces([]);
    setOpen(false);
    setActiveIndex(-1);
  };

  const handleKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "ArrowDown" && places.length > 0) {
      event.preventDefault();
      setOpen(true);
      setActiveIndex((index) => (index + 1) % places.length);
    } else if (event.key === "ArrowUp" && places.length > 0) {
      event.preventDefault();
      setOpen(true);
      setActiveIndex((index) => (index <= 0 ? places.length - 1 : index - 1));
    } else if (event.key === "Enter" && open && activeIndex >= 0) {
      event.preventDefault();
      choose(places[activeIndex]);
    } else if (event.key === "Escape") {
      setOpen(false);
      setActiveIndex(-1);
    }
  };

  const showInstruction = showSelectionError && value.trim().length > 0 && !selectedPlaceId;

  return (
    <div className="relative w-full min-w-0">
      <label htmlFor={`${id}-input`} className="sr-only">Search for a place</label>
      <div className="relative">
        <Search aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
        <input
          ref={inputRef}
          id={`${id}-input`}
          type="text"
          role="combobox"
          value={value}
          disabled={disabled}
          autoComplete="off"
          aria-autocomplete="list"
          aria-expanded={open && places.length > 0}
          aria-controls={listboxId}
          aria-activedescendant={activeIndex >= 0 ? `${listboxId}-option-${activeIndex}` : undefined}
          aria-describedby={showInstruction ? `${id}-instruction` : undefined}
          onFocus={() => { if (places.length) setOpen(true); }}
          onChange={(event) => {
            onChangeText(event.target.value);
            onSelectPlace(null);
            setActiveIndex(-1);
            setOpen(true);
          }}
          onKeyDown={handleKeyDown}
          placeholder="City, region, or country"
          className="block w-full min-w-0 rounded-xl border border-slate-700/70 bg-[#101a30] py-2.5 pl-10 pr-10 text-sm text-white placeholder:text-slate-500 outline-none transition focus:border-indigo-400 focus:ring-2 focus:ring-indigo-400/20 disabled:cursor-not-allowed disabled:opacity-50"
        />
        <ChevronDown aria-hidden="true" className={`pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400 transition-transform ${open ? "rotate-180" : ""}`} />
      </div>

      {showInstruction && (
        <p id={`${id}-instruction`} role="alert" className="mt-1.5 break-words text-xs leading-relaxed text-rose-300">
          Choose a suggested place or leave the field blank for a global scan.
        </p>
      )}

      {open && (places.length > 0 || loading) && (
        <ul
          id={listboxId}
          role="listbox"
          aria-label="Place suggestions"
          className="absolute z-50 mt-1 max-h-64 w-full min-w-0 overflow-y-auto overflow-x-hidden rounded-xl border border-slate-700 bg-[#101a30] p-1 shadow-xl"
        >
          {loading && places.length === 0 && (
            <li role="status" className="px-3 py-2 text-sm text-slate-400">Searching places…</li>
          )}
          {places.map((place, index) => (
            <li
              key={place.id}
              id={`${listboxId}-option-${index}`}
              role="option"
              aria-selected={index === activeIndex}
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => choose(place)}
              className={`flex min-w-0 cursor-pointer items-start gap-2 rounded-lg px-3 py-2 text-left ${index === activeIndex ? "bg-indigo-500/20" : "hover:bg-slate-800"}`}
            >
              <MapPin aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-indigo-300" />
              <span className="min-w-0 flex-1">
                <span className="block break-words text-sm font-medium text-white">{place.label}</span>
                <span className="mt-0.5 block break-words text-xs text-slate-400">{placeDescription(place)}</span>
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
