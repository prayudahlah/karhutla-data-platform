const LINKS = [
  { href: "/", label: "Beranda" },
  { href: "/peta", label: "Peta", active: true },
  { href: "/dashboard", label: "Dashboard" },
  { href: "/docs", label: "API" },
];

export default function Nav() {
  return (
    <nav className="peta-nav" aria-label="Navigasi utama">
      {LINKS.map((link) => (
        <a
          key={link.label}
          href={link.href}
          className={link.active ? "on" : ""}
          aria-current={link.active ? "page" : undefined}
        >
          {link.label}
        </a>
      ))}
    </nav>
  );
}
