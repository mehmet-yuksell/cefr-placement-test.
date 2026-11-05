import Link from "next/link";

export default function NotFound() {
  return (
    <main id="main" className="card mt-10 p-8 text-center">
      <h1 className="text-2xl font-extrabold text-ink">404</h1>
      <p className="mt-2 text-muted">Sayfa bulunamadı · Page not found</p>
      <Link href="/" className="btn-primary mt-5">
        ← Ana sayfa · Home
      </Link>
    </main>
  );
}
