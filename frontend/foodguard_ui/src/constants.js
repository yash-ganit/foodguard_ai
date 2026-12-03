export const CURRENT_USER = "Supervisor";
export const ESTABLISHMENTS_PAGE_SIZE = 20;
export const MAX_CHECKLIST_ITEMS = 50;
export const CHECKLIST_STATUSES = [
  "Not Verified",
  "Completed",
  "Partially Completed",
  "Not Completed",
];

export function emptyEstablishmentSuggestionMessage(establishment) {
  return `No checklist suggestions were returned from ${establishment.inspection_count} historic inspections or prior case records. Add checklist items manually.`;
}
