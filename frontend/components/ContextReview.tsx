"use client";
import { Setup } from "@/lib/api";
export default function ContextReview({
  setup,
  setSetup,
  context,
  onAnalyze,
  onConfirm,
  busy,
  documentInfo,
}: {
  setup: Setup;
  setSetup: (s: Setup) => void;
  context: any;
  onAnalyze: () => void;
  onConfirm: (notes: string) => void;
  busy: boolean;
  documentInfo: any;
}) {
  return (
    <section className="contextreview" aria-label="CV and job source review">
      <hr />
      <h3>Understand the role. Verify your story.</h3>
      <p className="muted">
        Without a CV, you can practice for a general role. Uploaded documents
        are parsed locally first; no automatic external processing.
      </p>
      {documentInfo && (
        <div className="notice">
          <strong>Local document extraction</strong>
          <p>
            {documentInfo.pages?.length} page(s) · {documentInfo.parser}
          </p>
          {documentInfo.local_metadata?.candidate_heading && (
            <p>
              Document heading (verify):{" "}
              {documentInfo.local_metadata.candidate_heading}
            </p>
          )}
          {documentInfo.local_metadata?.professional_links?.length > 0 && (
            <p>
              {documentInfo.local_metadata.professional_links.length} document
              links retained locally for review.
            </p>
          )}
          {documentInfo.warnings?.map((w: string) => (
            <p key={w}>{w}</p>
          ))}
        </div>
      )}
      <label className="checkline">
        <input
          type="checkbox"
          checked={!!setup.external_text_consent}
          onChange={(e) =>
            setSetup({ ...setup, external_text_consent: e.target.checked })
          }
        />
        I consent to sending reviewed CV/job text and my submitted answers to my
        selected model provider. Contact details are removed from CV inference.
      </label>
      <button type="button" disabled={busy} onClick={onAnalyze}>
        {busy ? "Understanding source context…" : "Review CV & job context"}
      </button>
      {context && (
        <div className="panelbody">
          <p className="muted">
            {context.mode} ·{" "}
            {context.reviewed
              ? "Confirmed for this session"
              : "Review before confirming"}
          </p>
          <h4>Professional profile</h4>
          {context.profile.professional_title && (
            <p>{context.profile.professional_title.name}</p>
          )}
          {[
            "summary",
            "skills",
            "roles",
            "education",
            "projects",
            "certifications",
            "accomplishments",
          ].map((key) => (
            <details key={key}>
              <summary>
                {key} · {context.profile[key]?.length || 0}
              </summary>
              {context.profile[key]?.map((f: any, i: number) => (
                <div key={i} className="datarow">
                  <div>
                    <strong>{f.name}</strong>
                    <p>{f.detail}</p>
                    <small>{f.application}</small>
                    {f.evidence.map((c: any, j: number) => (
                      <small key={j}>
                        {c.source_id}: “{c.quote}”
                      </small>
                    ))}
                  </div>
                </div>
              ))}
            </details>
          ))}
          <h4>Job understanding — {context.job.title}</h4>
          {context.job.seniority && (
            <p>Stated seniority: {context.job.seniority.name}</p>
          )}
          {[
            "required",
            "preferred",
            "responsibilities",
            "alternatives",
            "domains",
            "practical_experience",
            "behavioral_competencies",
          ].map((key) => (
            <details key={key}>
              <summary>
                {key} · {context.job[key]?.length || 0}
              </summary>
              {context.job[key]?.map((f: any, i: number) => (
                <div key={i}>
                  <p>{f.name}</p>
                  {f.evidence.map((c: any, j: number) => (
                    <small key={j}>
                      {c.source_id}: “{c.quote}”
                    </small>
                  ))}
                </div>
              ))}
            </details>
          ))}
          {[...context.profile.uncertainties, ...context.job.uncertainties].map(
            (u: string, i: number) => (
              <p className="muted" key={i}>
                {u}
              </p>
            ),
          )}
          <label>
            Corrections or interview focus notes
            <textarea
              aria-label="Source review notes"
              defaultValue={context.notes || ""}
              maxLength={2000}
              id="context-notes"
            />
          </label>
          <p className="muted">
            Notes express your practice preferences; they do not become verified
            CV experience.
          </p>
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              onConfirm(
                (
                  document.getElementById(
                    "context-notes",
                  ) as HTMLTextAreaElement
                )?.value || "",
              )
            }
          >
            Confirm reviewed sources
          </button>
        </div>
      )}
    </section>
  );
}
