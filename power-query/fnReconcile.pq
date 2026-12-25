// fnReconcile
// Flags every row of the left table (for example, the books ledger) as
// "Matched" or "Unmatched" against the right table (for example, the
// bank statement), matching on reference + amount. Reference comparison
// ignores case, spaces, and punctuation, because bank narrations mangle
// references ("CHQ-1042" in the books, "chq 1042" on the statement).
//
// Usage:
//   = fnReconcile(BooksLedger, BankStatement, "reference", "amount")
//
// The result is the left table with one extra column, MatchStatus.
// Filter MatchStatus = "Unmatched" to get the reconciling items, and run
// the function with the tables swapped to see unmatched statement items.
// Note: unlike tools/reconcile.py, this flags by key existence, so if the
// same reference + amount appears twice on the left and once on the
// right, both left rows show "Matched" - check duplicates separately.
let
    fnReconcile = (
        left as table,
        right as table,
        referenceColumn as text,
        amountColumn as text
    ) as table =>
        let
            Normalise = (value as any) as text =>
                Text.Select(
                    Text.Upper(Text.From(value ?? "")),
                    {"A".."Z", "0".."9"}
                ),
            AddKey = (source as table) as table =>
                Table.AddColumn(
                    source,
                    "__match_key",
                    each Normalise(Record.Field(_, referenceColumn))
                        & "|"
                        & Text.From(Number.Round(Record.Field(_, amountColumn), 2)),
                    type text
                ),
            LeftKeyed = AddKey(left),
            RightKeys = List.Distinct(
                Table.Column(AddKey(right), "__match_key")
            ),
            Flagged = Table.AddColumn(
                LeftKeyed,
                "MatchStatus",
                each if List.Contains(RightKeys, [__match_key])
                     then "Matched"
                     else "Unmatched",
                type text
            ),
            Result = Table.RemoveColumns(Flagged, {"__match_key"})
        in
            Result
in
    fnReconcile
