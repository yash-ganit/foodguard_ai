import { useEffect, useState } from "react";
import { apiGet, apiSend } from "../api.js";
import VisitDetail from "./VisitDetail.jsx";

function today() {
  const now = new Date();
  return [
    now.getFullYear(),
    String(now.getMonth() + 1).padStart(2, "0"),
    String(now.getDate()).padStart(2, "0"),
  ].join("-");
}

export default function VisitManager({ caseItem, onClose, onChanged }) {
  const [visits, setVisits] = useState([]);
  const [visit, setVisit] = useState(null);
  const [visitType, setVisitType] = useState("Scheduled");
  const [visitDate, setVisitDate] = useState(today);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const closed = caseItem.status === "CLOSED";

  useEffect(() => {
    let active = true;
    apiGet(`/cases/${encodeURIComponent(caseItem.id)}/visits`)
      .then((result) => active && setVisits(result))
      .catch((requestError) => active && setError(requestError.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [caseItem.id]);

  async function startVisit(event) {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      const created = await apiSend(
        `/cases/${encodeURIComponent(caseItem.id)}/visits`,
        "POST",
        { visit_type: visitType, visit_date: visitDate },
      );
      setVisit(created);
      setVisits((current) => [created, ...current]);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  }

  async function openVisit(visitId) {
    setError("");
    try {
      setVisit(await apiGet(`/visits/${encodeURIComponent(visitId)}`));
    } catch (requestError) {
      setError(requestError.message);
    }
  }

  return (
    <div className="dialog-backdrop">
      <section
        className="case-dialog visit-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="visits-heading"
      >
        <div className="visit-dialog-header">
          <div>
            <h2 id="visits-heading">Inspection visits</h2>
            <p>
              {caseItem.establishment} · Case {caseItem.id}
            </p>
          </div>
          <button className="history-toggle" type="button" onClick={onClose}>
            Close
          </button>
        </div>

        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}

        {visit ? (
          <VisitDetail
            caseItem={caseItem}
            visit={visit}
            setVisit={setVisit}
            setVisits={setVisits}
            onChanged={onChanged}
          />
        ) : (
          <>
            {closed ? (
              <p className="history-note">
                This case is closed. Visits are shown for reference and no
                new visit can be scheduled.
              </p>
            ) : (
              <form className="new-visit-form" onSubmit={startVisit}>
                <label>
                  Visit type
                  <select
                    value={visitType}
                    onChange={(event) => setVisitType(event.target.value)}
                  >
                    <option>Scheduled</option>
                    <option>Surprise</option>
                  </select>
                </label>
                <label>
                  Visit date
                  <input
                    type="date"
                    required
                    value={visitDate}
                    onChange={(event) => setVisitDate(event.target.value)}
                  />
                </label>
                <button className="primary-action" type="submit" disabled={saving}>
                  {saving ? "Scheduling…" : "Schedule visit"}
                </button>
              </form>
            )}

            <h3>Previous visits</h3>
            {loading ? (
              <p className="history-message">Loading visits…</p>
            ) : visits.length === 0 ? (
              <p className="history-message">No visits recorded for this case.</p>
            ) : (
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th scope="col">Visit</th>
                      <th scope="col">Date</th>
                      <th scope="col">Status</th>
                      <th scope="col">Checklist</th>
                    </tr>
                  </thead>
                  <tbody>
                    {visits.map((item) => (
                      <tr key={item.visit_id}>
                        <td>{item.visit_type}</td>
                        <td>{item.visit_date}</td>
                        <td>{item.status}</td>
                        <td>
                          <button
                            className="history-toggle"
                            type="button"
                            onClick={() => openVisit(item.visit_id)}
                          >
                            {item.status === "Draft" ? "Edit draft" : "View"}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </section>
    </div>
  );
}
