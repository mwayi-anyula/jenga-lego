import { useState } from "react";

// Brick colours; picked from the name so a person always gets the same colour.
const COLORS = ["bg-[#d01012]", "bg-[#0055bf]", "bg-[#237841]", "bg-[#f2a900]", "bg-[#7a3ea1]", "bg-[#e3632b]"];

function colorFor(name: string): string {
  let h = 0;
  for (const ch of name) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return COLORS[h % COLORS.length];
}

/** Profile picture, or the first letter of the name on a coloured tile. */
export default function Avatar({ src, name, className = "h-9 w-9 text-sm", rounded = "rounded-full" }: { src: string | null | undefined; name: string; className?: string; rounded?: string }) {
  const [failed, setFailed] = useState<string | null>(null);
  if (src && failed !== src)
    return <img src={src} alt="" className={`${className} ${rounded} shrink-0 bg-neutral-100 object-cover dark:bg-neutral-800`} onError={() => setFailed(src)} />;
  return (
    <span className={`${className} ${rounded} ${colorFor(name)} inline-flex shrink-0 items-center justify-center font-extrabold text-white`} aria-hidden>
      {(name || "?").charAt(0).toUpperCase()}
    </span>
  );
}
