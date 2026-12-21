-- What people want to follow, in their own words.
CREATE TABLE interests (
    id          bigserial PRIMARY KEY,
    description text NOT NULL CHECK (btrim(description) <> ''),
    active      boolean NOT NULL DEFAULT true,  -- deactivated, not deleted: judgments stay
    created_at  timestamptz NOT NULL DEFAULT now()
);

-- One verdict of the LLM judge per (interest, act). Irrelevant verdicts are kept too: together
-- they are the labelled data for evaluation and for fine-tuning a cheaper judge later.
CREATE TABLE judgments (
    interest_id bigint  NOT NULL REFERENCES interests(id) ON DELETE CASCADE,
    act_id      bigint  NOT NULL REFERENCES acts(id) ON DELETE CASCADE,
    day         date    NOT NULL,  -- the act's DOU day, copied for the daily lookup
    rank        int     NOT NULL,  -- position in the hybrid search results, from 1
    score       real    NOT NULL,  -- fused search score
    relevant    boolean NOT NULL,
    reason      text    NOT NULL,
    summary     text    NOT NULL,  -- plain Portuguese, empty when not relevant
    model       text    NOT NULL,  -- the judge's model
    judged_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (interest_id, act_id)
);
CREATE INDEX judgments_relevant_by_day ON judgments (interest_id, day) WHERE relevant;
