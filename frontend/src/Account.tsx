import { useState } from "react";
import { Link } from "react-router";
import { deleteAccount, type Me, messageOf } from "./api";

interface Props {
  me: Me;
  onLeave: () => void;
  onError: (problem: unknown) => void;
}

export function Account({ me, onLeave, onError }: Props) {
  const [error, setError] = useState("");

  async function remove() {
    if (!window.confirm("Delete your account and every question you asked? This can't be undone.")) return;
    try {
      await deleteAccount();
      onLeave();
    } catch (problem) {
      setError(messageOf(problem));
      onError(problem);
    }
  }

  return (
    <div className="wide">
      <h1>Account</h1>
      <dl className="facts">
        <dt>Signed in as</dt>
        <dd>{me.guest ? "A visitor, with no name or email" : me.email}</dd>
        <dt>Role</dt>
        <dd>
          {me.role === "manager" ? "Manager. You can see every document." : "Staff. Documents for managers are hidden."}
        </dd>
        <dt>Answers written by</dt>
        <dd>{me.demo ? "No AI. This is demo mode." : me.model.split("/").pop()}</dd>
      </dl>
      {error && (
        <p role="alert" className="problem">
          {error}
        </p>
      )}
      {me.can_delete ? (
        <>
          <button className="danger" onClick={remove}>
            Delete my account
          </button>
          <p className="quiet">
            Removes you and every question you asked. <Link to="/privacy">What is stored</Link>
          </p>
        </>
      ) : (
        <p className="quiet">The site owner set up this login, so only they can remove it.</p>
      )}
    </div>
  );
}
