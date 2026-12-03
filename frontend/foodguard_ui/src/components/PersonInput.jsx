import { useEffect, useId, useState } from "react";
import { apiGet } from "../api.js";

/**
 * Free-text name input with autocomplete suggestions from people already
 * known to the system (inspectors/reviewers used on past cases, plus
 * "Supervisor"). The PoC has no user directory, so any name can still be
 * typed; suggestions are just a convenience, not a constraint.
 */
export default function PersonInput({
  value,
  onChange,
  label,
  placeholder = "Type a name",
  required = false,
  autoFocus = false,
}) {
  const [people, setPeople] = useState([]);
  const listId = useId();

  useEffect(() => {
    let active = true;
    apiGet("/people")
      .then((result) => active && setPeople(result || []))
      .catch(() => active && setPeople([]));
    return () => {
      active = false;
    };
  }, []);

  return (
    <label>
      {label}
      <input
        type="text"
        list={listId}
        required={required}
        autoFocus={autoFocus}
        autoComplete="off"
        placeholder={placeholder}
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
      <datalist id={listId}>
        {people.map((person) => (
          <option key={person} value={person} />
        ))}
      </datalist>
    </label>
  );
}
