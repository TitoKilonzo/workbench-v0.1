import Link from "next/link";
import Faq from "@/components/site/Faq";
import FeatureExplorer from "@/components/site/FeatureExplorer";
import PipelineDemo from "@/components/site/PipelineDemo";
import Icon from "@/components/Icon";

export default function Home() {
  return (
    <>
      <section className="hero on-cobalt">
        <div className="wrap hero-grid">
          <div>
            <h1>Analysis your whole team can check, repeat and trust.</h1>
            <p className="lede">
              Clean, explore, model and report on data in one workbench. Every step is recorded,
              so a result can be reviewed next quarter by someone who was not in the room.
            </p>
            <div className="hero-actions">
              <Link className="btn btn-lime btn-lg" href="/signup">Create an account</Link>
              <Link className="btn btn-ghost btn-lg" href="/features">See what it does</Link>
            </div>
          </div>
          <PipelineDemo />
        </div>
      </section>

      <section className="section">
        <div className="wrap">
          <h2>From raw files to a finished report, in one place</h2>
          <p className="intro">Pick a stage to see what it covers.</p>
          <FeatureExplorer />
        </div>
      </section>

      <section className="section tint">
        <div className="wrap">
          <h2>Built so that results can be defended</h2>
          <p className="intro">Analysis that cannot be reproduced cannot be audited. These rules apply to everything in the workbench.</p>
          <div className="cols-3">
            <div className="feature"><span className="glyph"><Icon name="flow" /></span>
              <h3>Pipelines are data</h3>
              <p>Cleaning steps are stored as JSON and compiled to Polars. No hidden scripts, no copied cells.</p></div>
            <div className="feature"><span className="glyph"><Icon name="database" /></span>
              <h3>Versions never change</h3>
              <p>Each import and each pipeline run creates a new dataset version. Lineage shows how every table was made.</p></div>
            <div className="feature"><span className="glyph"><Icon name="shield" /></span>
              <h3>Access by project</h3>
              <p>Viewer, editor and owner roles per project, encrypted connection credentials and an audit log.</p></div>
          </div>
        </div>
      </section>

      <section className="section">
        <div className="wrap">
          <h2>Questions teams ask first</h2>
          <p className="intro">Still unsure? <Link href="/contact">Send us a message</Link>.</p>
          <Faq />
        </div>
      </section>

      <section className="cta-band on-cobalt">
        <div className="wrap">
          <h2>Bring one dataset and see the whole workflow.</h2>
          <div className="hero-actions">
            <Link className="btn btn-lime btn-lg" href="/signup">Create an account</Link>
            <Link className="btn btn-ghost btn-lg" href="/contact">Talk to us</Link>
          </div>
        </div>
      </section>
    </>
  );
}
