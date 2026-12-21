from grifo.adapters.postgres.llm_usage import PostgresLlmUsage


def test_spent_today_adds_input_and_output_tokens_of_today(db):
    usage = PostgresLlmUsage(db)
    usage.record("gemini-x", "judge", 900, 40)
    usage.record("gemini-x", "judge", 100, 10)
    db.execute(
        "INSERT INTO llm_calls (at, model, purpose, input_tokens, output_tokens)"
        " VALUES (now() - interval '2 days', 'gemini-x', 'judge', 5000, 5000)"
    )

    assert usage.spent_today() == 1050


def test_by_day_sums_calls_per_day_and_model(db):
    usage = PostgresLlmUsage(db)
    usage.record("gemini-x", "judge", 900, 40)
    usage.record("gemini-x", "judge", 100, 10)

    [(_day, model, calls, input_tokens, output_tokens)] = usage.by_day(days=7)

    assert (model, calls, input_tokens, output_tokens) == ("gemini-x", 2, 1000, 50)
