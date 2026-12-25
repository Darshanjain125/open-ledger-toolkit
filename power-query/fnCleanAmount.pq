// fnCleanAmount
// Converts messy amount values exported from ERPs and bank statements
// into numbers. Handles thousands separators, currency symbols,
// trailing Dr/Cr markers, and accounting parentheses for negatives.
//
// Examples:
//   fnCleanAmount("1,234.50")    -> 1234.5
//   fnCleanAmount("(2,000)")     -> -2000
//   fnCleanAmount("₹ 5,000 Cr")  -> -5000   (credit shown as negative)
//   fnCleanAmount(null)          -> null
let
    fnCleanAmount = (value as any) as nullable number =>
        let
            Text = if value = null then null else Text.Trim(Text.From(value)),
            IsCredit = Text <> null and Text.EndsWith(Text.Upper(Text), "CR"),
            IsDebit = Text <> null and Text.EndsWith(Text.Upper(Text), "DR"),
            WithoutMarker =
                if IsCredit or IsDebit
                then Text.Trim(Text.Start(Text, Text.Length(Text) - 2))
                else Text,
            IsParenthesised =
                WithoutMarker <> null
                and Text.StartsWith(WithoutMarker, "(")
                and Text.EndsWith(WithoutMarker, ")"),
            Inner =
                if IsParenthesised
                then Text.Middle(WithoutMarker, 1, Text.Length(WithoutMarker) - 2)
                else WithoutMarker,
            DigitsOnly =
                if Inner = null
                then null
                else Text.Select(Inner, {"0".."9", ".", "-"}),
            Parsed =
                if DigitsOnly = null or DigitsOnly = "" or DigitsOnly = "-"
                then null
                else Number.FromText(DigitsOnly),
            Signed =
                if Parsed = null then null
                else if IsParenthesised or IsCredit then -Number.Abs(Parsed)
                else Parsed
        in
            Signed
in
    fnCleanAmount
