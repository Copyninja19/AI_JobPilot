// `items` is a list of plain strings.
export default function InsightList({ title, icon: Icon, iconClass, items }) {
  return (
    <section className="panel p-5">
      <h3 className="flex items-center gap-2 font-semibold">
        <Icon size={18} className={iconClass} aria-hidden="true" />
        {title}
      </h3>
      {items.length === 0 ? (
        <p className="mt-4 text-sm text-muted">Nothing to show.</p>
      ) : (
        <ul className="mt-4 space-y-3">
          {items.map((item) => (
            <li key={item} className="flex gap-3 text-sm leading-relaxed">
              <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-muted" aria-hidden="true" />
              {item}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
