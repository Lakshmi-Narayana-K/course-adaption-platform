import { Link } from "react-router-dom";

import type { LeadershipDashboard } from "../api/types";
import { humanize } from "../lib/format";
import { EmptyState } from "./ui";

const CELL_TONES: Record<string, string> = {
  base_shared: "bg-slate-200 text-slate-700",
  in_review: "bg-amber-200 text-amber-900",
  adopted_as_is: "bg-sky-200 text-sky-900",
  university_approved: "bg-blue-200 text-blue-900",
  instructor_validation: "bg-violet-200 text-violet-900",
  changes_needed: "bg-orange-200 text-orange-900",
  conflict_review: "bg-rose-300 text-rose-900",
  validated: "bg-teal-200 text-teal-900",
  closed: "bg-emerald-300 text-emerald-900",
};

/** University x Course grid for one term; each cell is a rollout coloured by status. */
export function Heatmap({ heatmap }: { heatmap: LeadershipDashboard["heatmap"] }) {
  if (!heatmap.term || !heatmap.cells.length) return <EmptyState>No rollouts for this term.</EmptyState>;
  const cellFor = (university: string, course: string) => heatmap.cells.find((cell) => cell.university_code === university && cell.course_code === course);

  return (
    <div className="space-y-3">
      <div className="overflow-x-auto">
        <table className="text-xs" role="grid" aria-label={`Rollout heatmap for ${heatmap.term.code}`}>
          <thead>
            <tr>
              <th className="px-2 py-1 text-left text-slate-500">University \ Course</th>
              {heatmap.courses.map((course) => (
                <th key={course.code} title={course.title} className="px-2 py-1 text-slate-600">
                  {course.code}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {heatmap.universities.map((university) => (
              <tr key={university.code}>
                <th title={university.name} className="px-2 py-1 text-left font-medium text-slate-700">
                  {university.code}
                </th>
                {heatmap.courses.map((course) => {
                  const cell = cellFor(university.code, course.code);
                  return (
                    <td key={course.code} className="p-1">
                      {cell ? (
                        <Link
                          to={`/rollouts/${cell.rollout_id}`}
                          title={`${humanize(cell.status)} · ${cell.open_requests} open requests${cell.is_deviation ? " · deviation" : ""}`}
                          className={`flex h-14 w-28 flex-col justify-center rounded px-2 hover:ring-2 hover:ring-indigo-400 ${CELL_TONES[cell.status] ?? "bg-slate-100"}`}
                        >
                          <span className="font-medium">{humanize(cell.status)}</span>
                          <span className="opacity-80">
                            {cell.open_requests} open{cell.is_deviation ? " · Δ" : ""}
                          </span>
                        </Link>
                      ) : (
                        <div className="flex h-14 w-28 items-center justify-center rounded border border-dashed border-slate-200 text-slate-300">—</div>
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
        {Object.entries(CELL_TONES).map(([status, tone]) => (
          <span key={status} className={`rounded px-1.5 py-0.5 ${tone}`}>
            {humanize(status)}
          </span>
        ))}
        <span className="text-slate-500">Δ = deviation from base</span>
      </div>
    </div>
  );
}
