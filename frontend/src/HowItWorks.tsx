export function HowItWorks() {
  return (
    <main className="read">
      <h1>How it works</h1>
      <p className="lead">An AI writes the answer. Ordinary code decides whether you get to see it.</p>
      <ol className="steps">
        <li>
          <h2>Find the pages</h2>
          <p>
            It searches by exact words and by meaning, then joins the two lists. Pages you aren't allowed to see are
            removed by the database, before the AI gets anything.
          </p>
        </li>
        <li>
          <h2>Draft with quotes</h2>
          <p>The AI gets five short passages. It must give a word-for-word quote with every sentence it writes.</p>
        </li>
        <li>
          <h2>Check every quote</h2>
          <p>
            Code looks for each quote on the page and compares every number. A sentence that fails is thrown away.
          </p>
        </li>
        <li>
          <h2>Show the page</h2>
          <p>You see the answer next to the page it came from, with the line marked. No answer beats a guess.</p>
        </li>
      </ol>

      <h2>How often it finds the right page</h2>
      <p>
        Each test question has a known page. This counts how often that page was in the top five results, with a small
        test model. The last row was kept aside and run once, at the end.
      </p>
      <div className="table">
        <table>
          <thead>
            <tr>
              <th>Questions</th>
              <th>Right page found</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Clinic procedures</td>
              <td>25 of 26</td>
            </tr>
            <tr>
              <td>Real government guides</td>
              <td>24 of 26</td>
            </tr>
            <tr>
              <td>Kept aside</td>
              <td>19 of 20</td>
            </tr>
          </tbody>
        </table>
      </div>

      <h2>What it can't do</h2>
      <p>
        The check proves that a quote is real. It can't prove that the AI understood it, so read the page before you
        rely on an answer. Some guides are old, and answers from them say so.
      </p>

      <h2>The documents</h2>
      <p>
        Six clinic procedures were made up for this project. The other four are real public guides:{" "}
        <a href="https://stacks.cdc.gov/view/cdc/258326">CDC vaccine storage</a>,{" "}
        <a href="https://stacks.cdc.gov/view/cdc/257020">CDC infection prevention</a>,{" "}
        <a href="https://www.hhs.gov/sites/default/files/privacysummary.pdf">HHS privacy rule summary</a> and{" "}
        <a href="https://www.osha.gov/sites/default/files/publications/bbfact04.pdf">OSHA exposure incidents</a>. Those
        agencies have no connection to this project.
      </p>
    </main>
  );
}
