import type { Metadata } from "next";

export const metadata: Metadata = { title: "Impressum" };

// PLACEHOLDER. German law (§ 5 DDG) requires a complete Impressum before launch.
// Replace every [bracketed] value; this template is not legal advice.
export default function ImpressumPage() {
  return (
    <article className="mx-auto grid max-w-2xl gap-4">
      <h1 className="text-3xl font-semibold tracking-tight">Impressum</h1>
      <p className="rounded-md border border-dashed p-3 text-sm">
        Placeholder: replace the bracketed values before going live.
      </p>
      <h2 className="text-xl font-semibold">Angaben gemäß § 5 DDG</h2>
      <address className="not-italic">
        [Name / Firma und Rechtsform]
        <br />
        [Straße und Hausnummer]
        <br />
        [PLZ und Ort], [Land]
      </address>
      <h2 className="text-xl font-semibold">Kontakt</h2>
      <p>
        E-Mail: [E-Mail-Adresse]
        <br />
        Telefon: [Telefonnummer]
      </p>
      <h2 className="text-xl font-semibold">Vertreten durch</h2>
      <p>[Vertretungsberechtigte Person(en)]</p>
      <h2 className="text-xl font-semibold">Registereintrag und Umsatzsteuer</h2>
      <p>
        [Registergericht und Registernummer, falls vorhanden]
        <br />
        Umsatzsteuer-ID gemäß § 27a UStG: [USt-IdNr., falls vorhanden]
      </p>
    </article>
  );
}
