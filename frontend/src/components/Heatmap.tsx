import { motion } from "motion/react";
import { Link } from "react-router-dom";

import type { Heatmap as HeatmapData } from "../api/types";
import { humanize } from "../lib/format";
import { EmptyState } from "./ui";

const CELL_TONES: Record<string, string> = {
  shared: "bg-gray-200 text-gray-700",
  in_review: "bg-amber-200 text-amber-900",
  approved: "bg-blue-200 text-blue-900",
  live: "bg-emerald-300 text-emerald-900",
};

/** University x Course grid for one term; each cell is a rollout coloured by status. */
export function Heatmap({ heatmap }: { heatmap: HeatmapData }) {
  if (!heatmap.term || !heatmap.cells.length) return <EmptyState>No rollouts for this term.</EmptyState>;
  const cellFor = (university: string, course: string) => heatmap.cells.find((cell) => cell.university_code === university && cell.course_code === course);

  return (
    <div className="space-y-3">
      <div className="overflow-x-auto">
        <table className="text-xs" role="grid" aria-label={`Rollout heatmap for ${heatmap.term.code}`}>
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
                            title={`${humanize(cell.status)} · ${cell.version_label} · ${cell.open_requests} open requests`}
                            className={`flex h-14 w-28 flex-col justify-center rounded-sm px-2 transition-shadow hover:ring-2 hover:ring-blue-400 ${CELL_TONES[cell.status] ?? "bg-gray-100"}`}
                          >
                            <span className="font-medium">{humanize(cell.status)}</span>
                            <span className="opacity-80">
                              {cell.version_label} · {cell.open_requests} open
                            </span>
                          </Link>
                        </motion.div>
                      ) : (
                        <div className="flex h-14 w-28 items-center justify-center rounded-sm border border-dashed border-gray-200 text-gray-300">—</div>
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
          <span key={status} className={`rounded-sm px-1.5 py-0.5 ${tone}`}>
            {humanize(status)}
          </span>
        ))}
      </div>
    </div>
  );
}
