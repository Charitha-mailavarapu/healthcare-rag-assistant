import { Link } from "react-router";

export function Privacy() {
  return (
    <main className="read">
      <h1>Privacy</h1>
      <p className="lead">This is a portfolio project. Never enter patient information or anything private.</p>
      <h2>If you look around without signing up</h2>
      <p>
        You get a temporary account with no name or email. It is removed, with your questions, when someone new visits
        after two days have passed.
      </p>
      <h2>If you sign in with Google</h2>
      <p>
        The site stores your email address, the ID Google gives your account, and your role. It doesn't ask for
        your contacts, files or mail, and it can't see your password. The button comes
        from Google, so opening the sign-in page contacts Google.
      </p>
      <h2>Your questions</h2>
      <p>
        Each question is saved with the time and whether it was answered. The site owner, and anyone the owner made a
        manager, can read them. Your question and the matching passages are sent to the AI service that writes the
        answer.
      </p>
      <h2>Your internet address</h2>
      <p>
        It is saved when you sign in, to stop password guessing. Old entries are cleared the next time someone signs
        in, once 15 minutes have passed. The hosting company may keep its own logs.
      </p>
      <h2>Delete it</h2>
      <p>
        Open <Link to="/account">Account</Link> and choose "Delete my account". That removes you and every question
        you asked straight away. There are no adverts and no tracking. Your sign-in is kept in this browser tab only.
      </p>
    </main>
  );
}
