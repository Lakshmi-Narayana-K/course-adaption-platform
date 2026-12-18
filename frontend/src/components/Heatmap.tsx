import { motion } from "motion/react";
import { Link } from "react-router-dom";

import type { Heatmap as HeatmapData, RolloutStatus } from "../api/types";
import { EmptyState, STATUS_LABELS } from "./ui";

const CELLS: Record<RolloutStatus, { label: string; tone: string }> = {
  adaptation_requested: { label: "Adaptation requested", tone: "bg-purple-200 text-purple-900" },
  adaptation_declined: { label: "Declined", tone: "bg-gray-200 text-gray-700" },
  preparing_for_university: { label: "Prep (CSI)", tone: "bg-slate-200 text-slate-900" },
  awaiting_csi_head: { label: "With CSI Head", tone: "bg-violet-200 text-violet-900" },
  csi_head_changes_requested: { label: "Head asked changes", tone: "bg-orange-200 text-orange-900" },
  awaiting_university_review: { label: "University review", tone: "bg-sky-200 text-sky-900" },
  university_edits_requested: { label: "Edits requested", tone: "bg-amber-200 text-amber-900" },
  approved_by_university: { label: "Approved", tone: "bg-blue-200 text-blue-900" },
  with_content_team: { label: "Content team", tone: "bg-lime-200 text-lime-900" },
  csi_sequence_review: { label: "Sequence & slots", tone: "bg-fuchsia-200 text-fuchsia-900" },
  with_program_ops: { label: "Program Ops", tone: "bg-indigo-200 text-indigo-900" },
  live: { label: "Live", tone: "bg-emerald-300 text-emerald-900" },
  completed: { label: "Completed", tone: "bg-gray-200 text-gray-800" },
};

/** University x Course grid for one semester; each cell is a rollout coloured by status. */
export function Heatmap({ heatmap }: { heatmap: HeatmapData }) {
  if (!heatmap.cells.length) return <EmptyState>No rollouts for this semester.</EmptyState>;
  const cellFor = (university: string, course: string) => heatmap.cells.find((cell) => cell.university_code === university && cell.course_code === course);

  return (
    <div className="space-y-3">
      <div className="overflow-x-auto">
        <table className="text-xs" role="grid" aria-label={`Rollout heatmap for ${heatmap.term?.code ?? "batch"}`}>
          <thead>
            <tr>
              <th className="px-2 py-1 text-left text-gray-500">University \ Course</th>
              {heatmap.courses.map((course) => (
                <th key={course.code} title={course.title} className="px-2 py-1 text-gray-600">
                  {course.code}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {heatmap.universities.map((university, row) => (
              <tr key={university.code}>
                <th title={university.name} className="px-2 py-1 text-left font-medium text-gray-700">
                  {university.code}
                </th>
                {heatmap.courses.map((course, column) => {
                  const cell = cellFor(university.code, course.code);
                  return (
                    <td key={course.code} className="p-1">
                      {cell ? (
                        <motion.div initial={{ opacity: 0, scale: 0.9 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.25, delay: (row + column) * 0.03 }}>
                          <Link
                            to={`/rollouts/${cell.rollout_id}`}
                            title={`${STATUS_LABELS[cell.status]} · ${cell.version_label} · ${cell.edit_rounds} edit rounds`}
                            className={`flex h-14 w-32 flex-col justify-center rounded-sm px-2 transition-shadow hover:ring-2 hover:ring-blue-400 ${CELLS[cell.status].tone}`}
                          >
                            <span className="font-medium">{CELLS[cell.status].label}</span>
                            <span className="opacity-80">
                              {cell.version_label}
                              {cell.edit_rounds > 0 && ` · ${cell.edit_rounds} edit round${cell.edit_rounds > 1 ? "s" : ""}`}
                            </span>
                          </Link>
                        </motion.div>
                      ) : (
                        <div className="flex h-14 w-32 items-center justify-center rounded-sm border border-dashed border-gray-200 text-gray-300">—</div>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap gap-2 text-xs">
        {Object.entries(CELLS).map(([status, { label, tone }]) => (
          <span key={status} className={`rounded-sm px-1.5 py-0.5 ${tone}`}>
            {label}
          </span>
        ))}
      </div>
    </div>
  );
}
