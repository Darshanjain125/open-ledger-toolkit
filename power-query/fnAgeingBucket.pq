// fnAgeingBucket
// Returns a standard ageing bucket for an open item, based on the
// number of days between the item date and a reference date
// (usually the reporting date).
//
// Examples (reference date 31 Jan 2026):
//   fnAgeingBucket(#date(2026,1,20), #date(2026,1,31)) -> "0-30"
//   fnAgeingBucket(#date(2025,10,1), #date(2026,1,31)) -> "90+"
let
    fnAgeingBucket = (itemDate as nullable date, referenceDate as date) as text =>
        let
            Days = if itemDate = null then null else Duration.Days(referenceDate - itemDate),
            Bucket =
                if Days = null then "No date"
                else if Days <= 0 then "Not due"
                else if Days <= 30 then "0-30"
                else if Days <= 60 then "31-60"
                else if Days <= 90 then "61-90"
                else "90+"
        in
            Bucket
in
    fnAgeingBucket
