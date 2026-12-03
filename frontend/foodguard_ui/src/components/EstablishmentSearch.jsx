import { useCallback, useEffect, useState } from "react";
import { apiGet } from "../api.js";
import { ESTABLISHMENTS_PAGE_SIZE } from "../constants.js";
import EstablishmentsTable from "./EstablishmentsTable.jsx";
import CaseForm from "./CaseForm.jsx";

export default function EstablishmentSearch({ onCaseChanged }) {
  const [query, setQuery] = useState("");
  const [facilityType, setFacilityType] = useState("");
  const [since, setSince] = useState("");
  const [facilityTypes, setFacilityTypes] = useState([]);
  const [establishments, setEstablishments] = useState([]);
  const [offset, setOffset] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [expandedKey, setExpandedKey] = useState(null);
  const [history, setHistory] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState("");
  const [suggestedChecklists, setSuggestedChecklists] = useState({});
  const [caseForm, setCaseForm] = useState(null);

  useEffect(() => {
    apiGet("/establishments/facility-types")
      .then((result) => setFacilityTypes(result || []))
      .catch(() => setFacilityTypes([]));
  }, []);

  useEffect(() => {
    let active = true;
    const search = query.trim();

    const timeout = setTimeout(async () => {
      setLoading(true);
      setError("");
      try {
        const params = new URLSearchParams({
          limit: String(ESTABLISHMENTS_PAGE_SIZE),
          offset: String(offset),
        });
        if (search) params.set("q", search);
        if (facilityType) params.set("facility_type", facilityType);
        if (since) params.set("since", since);
        const result = await apiGet(`/establishments/search?${params}`);
        if (active) {
          setEstablishments((current) =>
            offset === 0
              ? result.establishments
              : [...current, ...result.establishments],
          );
          setHasMore(result.has_more);
        }
      } catch (requestError) {
        if (active) {
          setError(requestError.message);
        }
      } finally {
        if (active) setLoading(false);
      }
    }, 250);

    return () => {
      active = false;
      clearTimeout(timeout);
    };
  }, [query, facilityType, since, offset]);

  useEffect(() => {
    if (expandedKey === null) return;
    let active = true;
    setHistory([]);
    setHistoryLoading(true);
    setHistoryError("");
    apiGet(`/establishments/${expandedKey}/inspections`)
      .then((result) => active && setHistory(result))
      .catch((requestError) => {
        if (active) setHistoryError(requestError.message);
      })
      .finally(() => {
        if (active) setHistoryLoading(false);
      });

    return () => {
      active = false;
    };
  }, [expandedKey]);

  function resetAndReload() {
    setOffset(0);
    setEstablishments([]);
    setHasMore(false);
    setLoading(true);
    setExpandedKey(null);
    setError("");
  }

  function updateQuery(value) {
    setQuery(value);
    resetAndReload();
  }

  function updateFacilityType(value) {
    setFacilityType(value);
    resetAndReload();
  }

  function updateSince(value) {
    setSince(value);
    resetAndReload();
  }

  const handleSuggestedChecklist = useCallback((inspectionId, items) => {
    setSuggestedChecklists((current) => ({
      ...current,
      [inspectionId]: items,
    }));
  }, []);

  function openCaseForm(inspection, establishment) {
    setCaseForm({
      inspection,
      establishment,
      checklist: suggestedChecklists[inspection.inspection_id] || [],
    });
  }

  const hasFilters = Boolean(query.trim() || facilityType || since);

  return (
    <section className="case-section" aria-labelledby="history-heading">
      <div className="section-header">
        <div>
          <h2 id="history-heading">Establishments</h2>
          <p>
            Browse Gold-layer establishments, most recently inspected first,
            or search and filter to narrow the list.
          </p>
        </div>
      </div>

      <div className="establishment-filters">
        <label className="search">
          <span className="visually-hidden">Search establishments</span>
          <input
            type="search"
            placeholder="Search by name, address, license, or ID"
            value={query}
            onChange={(event) => updateQuery(event.target.value)}
          />
        </label>
        <label className="filter-field">
          <span className="visually-hidden">Facility type</span>
          <select
            value={facilityType}
            onChange={(event) => updateFacilityType(event.target.value)}
          >
            <option value="">All facility types</option>
            {facilityTypes.map((type) => (
              <option key={type} value={type}>
                {type}
              </option>
            ))}
          </select>
        </label>
        <label className="filter-field">
          <span className="visually-hidden">Last inspection since</span>
          <input
            type="date"
            value={since}
            onChange={(event) => updateSince(event.target.value)}
            title="Last inspection on or after"
          />
        </label>
        {hasFilters && (
          <button
            className="text-action"
            type="button"
            onClick={() => {
              setQuery("");
              setFacilityType("");
              setSince("");
              resetAndReload();
            }}
          >
            Clear filters
          </button>
        )}
      </div>

      <p className="history-note">
        {hasFilters
          ? "Showing establishments matching your search and filters."
          : "Showing establishments ordered by most recent inspection. Search or filter to narrow the list."}
        {" "}Each case links to one Gold inspection; the establishment-level
        action uses the most recent inspection without a linked case.
      </p>

      {error && (
        <p className="error" role="alert">
          Could not load establishments: {error}. Check that the API is
          running.
        </p>
      )}

      <EstablishmentsTable
        establishments={establishments}
        loading={loading}
        error={error}
        expandedKey={expandedKey}
        setExpandedKey={setExpandedKey}
        history={history}
        historyLoading={historyLoading}
        historyError={historyError}
        suggestedChecklists={suggestedChecklists}
        onSuggestedChecklist={handleSuggestedChecklist}
        onCreateCase={openCaseForm}
      />

      {hasMore && (
        <div className="load-more">
          <button
            className="history-toggle"
            type="button"
            disabled={loading}
            onClick={() => setOffset(establishments.length)}
          >
            {loading ? "Loading…" : "Show more"}
          </button>
        </div>
      )}
      {caseForm && (
        <CaseForm
          mode="create"
          inspection={caseForm.inspection}
          establishment={caseForm.establishment}
          initialChecklist={caseForm.checklist}
          onClose={() => setCaseForm(null)}
          onSaved={(createdCase) => {
            setHistory((current) =>
              current.map((item) =>
                item.inspection_id === createdCase.inspection_id
                  ? {
                      ...item,
                      case_id: createdCase.case_id,
                      case_status: createdCase.status,
                    }
                  : item,
              ),
            );
            setCaseForm(null);
            onCaseChanged();
          }}
        />
      )}
    </section>
  );
}
