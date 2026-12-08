const QUESTIONS = [
  { q: "Where does my data live?",
    a: "In your own deployment. Uploaded files and generated artifacts go to S3-compatible storage you choose, and metadata goes to your PostgreSQL database. Nothing is sent to a third party." },
  { q: "Can the browser see all my rows?",
    a: "No. The browser receives previews of a few hundred rows and aggregates for charts. Full runs happen on the server as background jobs." },
  { q: "What happens to a dataset when I clean it?",
    a: "The original is never changed. Running a pipeline creates a new dataset version that points back to its parent, so lineage is always traceable." },
  { q: "Can I reproduce a result outside the workbench?",
    a: "Yes. Any pipeline exports as a standalone Python script that uses Polars, so the work does not depend on the workbench being available." },
  { q: "Who can see a project?",
    a: "Only its members. Roles are set per project: viewers read, editors change, owners manage the team. Sensitive actions are written to an audit log." },
  { q: "Can we run it on our own infrastructure?",
    a: "That is how it is designed to run. A Docker Compose file starts the web app, API, worker, scheduler, PostgreSQL, Redis and a TLS proxy." },
];

export default function Faq() {
  return (
    <div className="faq narrow">
      {QUESTIONS.map((x) => (
        <details key={x.q}><summary>{x.q}</summary><p>{x.a}</p></details>
      ))}
    </div>
  );
}
