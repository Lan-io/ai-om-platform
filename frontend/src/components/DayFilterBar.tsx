import {
  DAY_FILTER_LABELS,
  DAY_FILTERS,
  type DayFilter,
} from "../day/filter";

type Props = {
  filter: DayFilter;
  count: number;
  total: number;
  onChange: (next: DayFilter) => void;
};

export function DayFilterBar({ filter, count, total, onChange }: Props) {
  return (
    <section className="panel day-filter-panel">
      <h2>筛选</h2>
      <div className="day-filters">
        {DAY_FILTERS.map((key) => (
          <button
            key={key}
            type="button"
            className={key === filter ? "day-filter active" : "day-filter"}
            onClick={() => onChange(key)}
          >
            {DAY_FILTER_LABELS[key]}
          </button>
        ))}
      </div>
      <p className="muted-copy day-filter-count">
        当前 {count} 台（共 {total} 台）
      </p>
    </section>
  );
}
