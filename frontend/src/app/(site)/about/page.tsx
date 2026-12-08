import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "About" };

export default function About() {
  return (
    <>
      <section className="page-head on-cobalt">
        <div className="wrap">
          <h1>Analysis should survive its author leaving</h1>
          <p>The workbench exists because most analysis breaks the moment the person who did it moves on.</p>
        </div>
      </section>
      <section className="section">
        <div className="wrap narrow prose">
          <h2>Why we built it</h2>
          <p className="intro" style={{ color: "inherit" }}>
            Spreadsheets and notebooks make it easy to get an answer and hard to explain how you
            got it. Cleaning happens by hand, versions are named final-2, and nobody can say which
            file fed which report.
          </p>
          <p>The workbench treats the method as part of the result. Cleaning steps are data, datasets are
            immutable versions, and reports, charts and models all point back to the version they
            came from.</p>
        </div>
      </section>
      <section className="section tint">
        <div className="wrap">
          <h2>What we hold to</h2>
          <p className="intro">These principles decide what gets built and what gets refused.</p>
          <div className="cols-3">
            <div className="feature"><h3>Reproducible first</h3><p>If a result cannot be rebuilt from its recorded steps, it is a bug.</p></div>
            <div className="feature"><h3>Honest about limits</h3><p>Previews say they are samples. Models are compared with a baseline. Unsupported features are listed, not hidden.</p></div>
            <div className="feature"><h3>Your infrastructure</h3><p>Data stays in your storage and database. No hosted dependency is required.</p></div>
          </div>
        </div>
      </section>
      <section className="cta-band on-cobalt">
        <div className="wrap">
          <h2>Want to talk about your use case?</h2>
          <Link className="btn btn-lime btn-lg" href="/contact">Contact us</Link>
        </div>
      </section>
    </>
  );
}
