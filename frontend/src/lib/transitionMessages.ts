/** User-visible success text after a rollout transition completes. */
export function transitionSuccessMessage(action: string, label?: string): string {
  const messages: Record<string, string> = {
    approve_and_send: "Approved and sent to the university.",
    send_to_university: "Sent to the university.",
    approve: "University approval recorded.",
    request_edits: "Edit request sent to CSI.",
    accept_adaptation_request: "Adaptation accepted — prep started.",
    hand_over_to_content: "Handed over to the content team.",
    submit_prod_sequence: "Prod Sequence submitted to CSI.",
    hand_over_to_program_ops: "Handed over to Program Ops.",
    mark_loaded_in_teachos: "Marked live in TeachOS.",
    request_changes: "Sent back to the coordinator.",
    request_content_fixes: "Sent back to the content team.",
    return_to_csi: "Returned to CSI for slot review.",
    submit_to_csi_head: "Submitted to the CSI Head for approval.",
    decline_adaptation_request: "Adaptation request declined.",
  };
  return messages[action] ?? (label ? `${label} completed.` : "Update saved.");
}