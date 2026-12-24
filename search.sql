-- Fuse ranks, since text relevance and cosine distance have different scales.
WITH lexical AS (
    SELECT source, chunk, row_number() OVER (
        ORDER BY ts_rank_cd(to_tsvector('english', body),
                 plainto_tsquery('english', %(query)s)) DESC, source, chunk
    ) AS lr
    FROM passages
    WHERE to_tsvector('english', body) @@ plainto_tsquery('english', %(query)s)
    ORDER BY lr LIMIT 40
), semantic AS (
    SELECT source, chunk, row_number() OVER (
        ORDER BY embedding <=> %(embedding)s::vector, source, chunk
    ) AS vr
    FROM passages
    WHERE embedding <=> %(embedding)s::vector <= 0.48
    ORDER BY vr LIMIT 40
), fused AS (
    SELECT source, chunk, lr, vr,
        coalesce(1.0 / (60 + lr), 0) + coalesce(1.0 / (60 + vr), 0) AS score
    FROM lexical FULL JOIN semantic USING (source, chunk)
)
SELECT source, chunk, page, body, lr, vr
FROM fused JOIN passages USING (source, chunk)
ORDER BY score DESC, source, chunk
LIMIT %(k)s;
