export type IconName =
  | "shield"
  | "database"
  | "chart"
  | "model"
  | "dataset"
  | "settings"
  | "spark"
  | "history"
  | "check"
  | "download"
  | "refresh"
  | "lock"
  | "arrow";

export function Icon({ name }: { name: IconName }) {
  const common = { fill: "none", stroke: "currentColor", strokeWidth: 1.8 };
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" {...common}>
      {name === "shield" && (
        <>
          <path d="M12 2.5 20 6v5.4c0 5.1-3.4 8.6-8 10.1-4.6-1.5-8-5-8-10.1V6l8-3.5Z" />
          <path d="m8.6 12 2.1 2.1 4.8-5" />
        </>
      )}
      {name === "database" && (
        <>
          <ellipse cx="12" cy="5" rx="8" ry="3" />
          <path d="M4 5v6c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 11v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6" />
        </>
      )}
      {name === "chart" && <path d="M4 20V10h4v10H4Zm6 0V4h4v16h-4Zm6 0v-7h4v7h-4Z" />}
      {name === "model" && (
        <>
          <circle cx="6" cy="6" r="2.5" />
          <circle cx="18" cy="6" r="2.5" />
          <circle cx="12" cy="18" r="2.5" />
          <path d="M8.5 6h7M7.3 8l3.5 7.7M16.7 8l-3.5 7.7" />
        </>
      )}
      {name === "dataset" && (
        <>
          <path d="M4 4h16v16H4zM4 9h16M9 4v16" />
          <path d="M12 13h5M12 16h3" />
        </>
      )}
      {name === "settings" && (
        <>
          <circle cx="12" cy="12" r="3" />
          <path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-2.8 2.8-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.6v.2h-4V21a1.7 1.7 0 0 0-1-1.6 1.7 1.7 0 0 0-1.9.3l-.1.1L4.2 17l.1-.1a1.7 1.7 0 0 0 .3-1.9A1.7 1.7 0 0 0 3 14H2.8v-4H3a1.7 1.7 0 0 0 1.6-1 1.7 1.7 0 0 0-.3-1.9L4.2 7 7 4.2l.1.1A1.7 1.7 0 0 0 9 4.6a1.7 1.7 0 0 0 1-1.6v-.2h4V3a1.7 1.7 0 0 0 1 1.6 1.7 1.7 0 0 0 1.9-.3l.1-.1L19.8 7l-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.6 1h.2v4H21a1.7 1.7 0 0 0-1.6 1Z" />
        </>
      )}
      {name === "spark" && (
        <>
          <path d="m12 2 1.5 5.5L19 9l-5.5 1.5L12 16l-1.5-5.5L5 9l5.5-1.5L12 2Z" />
          <path d="m19 15 .7 2.3L22 18l-2.3.7L19 21l-.7-2.3L16 18l2.3-.7L19 15Z" />
        </>
      )}
      {name === "history" && <path d="M3 12a9 9 0 1 0 3-6.7L3 8m0-5v5h5M12 7v5l3 2" />}
      {name === "check" && <path d="m5 12 4 4L19 6" />}
      {name === "download" && <path d="M12 3v12m-5-5 5 5 5-5M4 20h16" />}
      {name === "refresh" && <path d="M20 6v5h-5M4 18v-5h5m9.5-4A7.5 7.5 0 0 0 6 6l-2 2m1.5 7A7.5 7.5 0 0 0 18 18l2-2" />}
      {name === "lock" && <path d="M6 10h12v10H6zM8.5 10V7.5a3.5 3.5 0 0 1 7 0V10M12 14v2" />}
      {name === "arrow" && <path d="m9 18 6-6-6-6" />}
    </svg>
  );
}
