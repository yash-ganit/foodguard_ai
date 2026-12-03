import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useMemo, useState } from "react";
import { useApiGet } from "../hooks/useApi.js";

/** ISO (YYYY-MM-DD) for today and for `daysAgo` days before today, in the
 * browser's local timezone \u2014 used to default the filter to the last month. */
function isoDaysAgo(daysAgo) {
  const date = new Date();
  date.setDate(date.getDate() - daysAgo);
  return date.toISOString().slice(0, 10);
}

const DEFAULT_START_DATE = isoDaysAgo(30);
const DEFAULT_END_DATE = isoDaysAgo(0);

const RANGE_PRESETS = [
  { key: "1m", label: "Last month", days: 30 },
  { key: "1y", label: "Last year", days: 365 },
  { key: "2y", label: "Last 2 years", days: 730 },
  { key: "5y", label: "Last 5 years", days: 1825 },
  { key: "10y", label: "Last 10 years", days: 3650 },
  { key: "all", label: "All available data", days: null },
];

const TIER_COLORS = {
  critical: "#c0392b",
  serious: "#d68910",
  minor: "#7f8c8d",
};

const STATUS_COLORS = [
  "#2e86de",
  "#10ac84",
  "#ee5253",
  "#f6b93b",
  "#8854d0",
  "#576574",
];

export default function AnalyticsView() {
  const [startDate, setStartDate] = useState(DEFAULT_START_DATE);
  const [endDate, setEndDate] = useState(DEFAULT_END_DATE);

  function truncateLabel(text, maxLength = 28) {
    if (!text) return text;
    return text.length > maxLength
      ? `${text.slice(0, maxLength - 1)}\u2026`
      : text;
  }

  const path = useMemo(() => {
    const params = new URLSearchParams();
    if (startDate) params.set("start_date", startDate);
    if (endDate) params.set("end_date", endDate);
    const query = params.toString();
    return query ? `/analytics?${query}` : "/analytics";
  }, [startDate, endDate]);

  const { data, loading, error, refetch } = useApiGet(path, {
    deps: [startDate, endDate],
  });
  const activePreset = RANGE_PRESETS.find((preset) =>
    preset.days === null
      ? startDate === "" && endDate === ""
      : startDate === isoDaysAgo(preset.days) && endDate === DEFAULT_END_DATE,
  );

  function applyPreset(days) {
    if (days === null) {
      setStartDate("");
      setEndDate("");
      return;
    }
    setStartDate(isoDaysAgo(days));
    setEndDate(isoDaysAgo(0));
  }

  return (
    <section className="case-section" aria-labelledby="analytics-heading">
      <div className="section-header">
        <div>
          <h2 id="analytics-heading">Analytics</h2>
          <p>
            Aggregate statistics across cases, cited violations, and
            establishment history \u2014 defaulting to the last month. The date
            range below filters cases by their due or close date, and violations/establishments by
            inspection date.
          </p>
        </div>
        <button className="history-toggle" type="button" onClick={refetch}>
          Refresh
        </button>
      </div>

      <div className="analytics-filters" role="group" aria-label="Filter by date range">
        <label>
          From
          <input
            type="date"
            value={startDate}
            onChange={(event) => setStartDate(event.target.value)}
          />
        </label>
        <label>
          To
          <input
            type="date"
            value={endDate}
            onChange={(event) => setEndDate(event.target.value)}
          />
        </label>
        <label>
          Quick range
          <select
            value={activePreset ? activePreset.key : "custom"}
            onChange={(event) => {
              const preset = RANGE_PRESETS.find(
                (item) => item.key === event.target.value,
              );
              if (preset) applyPreset(preset.days);
            }}
          >
            {!activePreset && <option value="custom">Custom range</option>}
            {RANGE_PRESETS.map((preset) => (
              <option key={preset.key} value={preset.key}>
                {preset.label}
              </option>
            ))}
          </select>
        </label>
      </div>

      {error && (
        <p className="error" role="alert">
          Could not load analytics: {error}. Check that the API is running.
        </p>
      )}

      {loading && !data && <p className="history-note">Loading analytics&hellip;</p>}

      {data && (
        <div className="analytics-grid">
          <article className="analytics-card">
            <h3>Cases by status</h3>
            {(() => {
              const nonZero = data.case_status_breakdown.filter(
                (entry) => entry.count > 0,
              );
              return nonZero.length > 0 ? (
                <ResponsiveContainer width="100%" height={260}>
                  <PieChart>
                    <Pie
                      data={nonZero}
                      dataKey="count"
                      nameKey="status"
                      outerRadius={80}
                      label={({ count }) => count}
                    >
                      {nonZero.map((entry, index) => (
                        <Cell
                          key={entry.status}
                          fill={STATUS_COLORS[index % STATUS_COLORS.length]}
                        />
                      ))}
                    </Pie>
                    <Tooltip />
                    <Legend
                      formatter={(value, entry) => entry.payload.status}
                      wrapperStyle={{ fontSize: 12 }}
                    />
                  </PieChart>
                </ResponsiveContainer>
              ) : (
                <p className="history-note">No cases in this date range.</p>
              );
            })()}
            <ul className="analytics-status-list">
              {data.case_status_breakdown.map((entry) => (
                <li key={entry.status}>
                  <span>{entry.status}</span>
                  <strong>{entry.count}</strong>
                </li>
              ))}
            </ul>
            <dl className="analytics-stats">
              <div>
                <dt>Overdue cases</dt>
                <dd>{data.case_timing.overdue_count}</dd>
              </div>
              <div>
                <dt>Avg. days open to close</dt>
                <dd>
                  {data.case_timing.avg_days_to_close ?? "\u2014"}
                </dd>
              </div>
            </dl>
          </article>

          <article className="analytics-card analytics-card-wide">
            <h3>Most cited violations</h3>
            <ResponsiveContainer width="100%" height={Math.max(300, data.top_violations.length * 42)}>
              <BarChart
                data={data.top_violations}
                layout="vertical"
                margin={{ left: 16, right: 16 }}
                barCategoryGap={12}
              >
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis type="number" allowDecimals={false} />
                <YAxis
                  type="category"
                  dataKey="description"
                  width={200}
                  tick={{ fontSize: 12 }}
                  tickFormatter={(value) => truncateLabel(value)}
                  interval={0}
                />
                <Tooltip
                  formatter={(value, name) => [value, name]}
                  labelFormatter={(label) => label}
                />
                <Bar dataKey="citation_count" name="Citations">
                  {data.top_violations.map((entry) => (
                    <Cell
                      key={entry.code}
                      fill={TIER_COLORS[entry.tier] || "#576574"}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
            <p className="history-note">
              Colored by severity tier: critical, serious, minor.
            </p>
          </article>

          <article className="analytics-card">
            <h3>Violations by severity tier</h3>
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={data.violation_tier_totals}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="tier" />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="count" name="Citations">
                  {data.violation_tier_totals.map((entry) => (
                    <Cell
                      key={entry.tier}
                      fill={TIER_COLORS[entry.tier] || "#576574"}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </article>

          <article className="analytics-card analytics-card-wide">
            <h3>Top establishments by violations</h3>
            <ResponsiveContainer width="100%" height={Math.max(300, data.top_establishments.length * 42)}>
              <BarChart
                data={data.top_establishments}
                layout="vertical"
                margin={{ left: 16, right: 16 }}
                barCategoryGap={12}
              >
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis type="number" allowDecimals={false} />
                <YAxis
                  type="category"
                  dataKey="name"
                  width={200}
                  tick={{ fontSize: 12 }}
                  tickFormatter={(value) => truncateLabel(value)}
                  interval={0}
                />
                <Tooltip labelFormatter={(label) => label} />
                <Bar dataKey="violation_count" name="Violations" fill="#2e86de" />
              </BarChart>
            </ResponsiveContainer>
          </article>

          <article className="analytics-card analytics-card-wide">
            <h3>Establishments by facility type</h3>
            {data.facility_type_breakdown.length === 0 ? (
              <p className="history-note">No establishment data is available.</p>
            ) : (
              <ResponsiveContainer
                width="100%"
                height={Math.max(260, data.facility_type_breakdown.length * 36)}
              >
                <BarChart
                  data={data.facility_type_breakdown}
                  layout="vertical"
                  margin={{ left: 16, right: 16 }}
                >
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis type="number" allowDecimals={false} />
                  <YAxis
                    type="category"
                    dataKey="facility_type"
                    width={160}
                    tick={{ fontSize: 12 }}
                    tickFormatter={(value) => truncateLabel(value, 22)}
                    interval={0}
                  />
                  <Tooltip
                    formatter={(value, name, { payload }) =>
                      name === "Establishments"
                        ? [
                            `${value} establishments \u00b7 ${payload.inspection_count} inspections \u00b7 ${payload.fail_count} fails`,
                            payload.facility_type,
                          ]
                        : [value, name]
                    }
                  />
                  <Bar
                    dataKey="establishment_count"
                    name="Establishments"
                    fill="#2e86de"
                  />
                </BarChart>
              </ResponsiveContainer>
            )}
          </article>
        </div>
      )}
    </section>
  );
}
