//! Bounded, filesystem-independent preview process. No path or shell input.
#![forbid(unsafe_code)]
use brainnet_code_editor::{Edit, Editor, MAX_BUFFER_BYTES};
use std::io::{self, Read, Write};

fn preview(input: &[u8]) -> Result<String, String> {
    let split = input.iter().position(|x| *x == b'\n').ok_or("HEADER")?;
    if split > 128 { return Err("HEADER".into()); }
    let header = std::str::from_utf8(&input[..split]).map_err(|_| "HEADER")?;
    let fields: Vec<&str> = header.split_ascii_whitespace().collect();
    if fields.len() != 6 || fields[0] != "BNEDIT1" { return Err("PROTOCOL".into()); }
    let nums: Vec<usize> = fields[1..].iter().map(|s| s.parse::<usize>())
        .collect::<Result<_, _>>().map_err(|_| "NUMBER")?;
    let (start, end, original_len, expected_len, replacement_len) =
        (nums[0], nums[1], nums[2], nums[3], nums[4]);
    if [original_len, expected_len, replacement_len].iter().any(|&n| n > MAX_BUFFER_BYTES) {
        return Err("SIZE".into());
    }
    let data = &input[split+1..];
    let boundary = original_len.checked_add(expected_len).ok_or("SIZE")?;
    if boundary.checked_add(replacement_len) != Some(data.len()) { return Err("LENGTH".into()); }
    let decode = |bytes: &[u8]| String::from_utf8(bytes.to_vec()).map_err(|_| "UTF8".to_owned());
    let editor = Editor::new(decode(&data[..original_len])?).map_err(|e| format!("{e:?}"))?;
    let edit = Edit {start, end, expected: decode(&data[original_len..boundary])?,
        replacement: decode(&data[boundary..])?};
    let result = editor.preview(0, &[edit]).map_err(|e| format!("{e:?}"))?;
    Ok(result.text)
}

fn main() {
    let mut data = Vec::new();
    let limit = (3 * MAX_BUFFER_BYTES + 130) as u64;
    if io::stdin().lock().take(limit).read_to_end(&mut data).is_err() || data.len() as u64 == limit {
        eprintln!("INPUT_LIMIT"); std::process::exit(2);
    }
    match preview(&data) {
        Ok(text) => {
            if io::stdout().lock().write_all(text.as_bytes()).is_err() { std::process::exit(3); }
        }
        Err(err) => { eprintln!("{err}"); std::process::exit(2); }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn literal_preview_and_crlf() {
        let original = "aç\r\nb\r\n";
        let expected = "ç";
        let replacement = "ão";
        let input = format!("BNEDIT1 1 3 {} {} {}\n{}{}{}", original.len(), expected.len(), replacement.len(), original, expected, replacement);
        assert_eq!(preview(input.as_bytes()).unwrap(), "aão\r\nb\r\n");
    }
    #[test]
    fn rejects_bad_original_and_trailing_bytes() {
        assert_eq!(preview(b"BNEDIT1 0 1 3 1 1\nabcxy").unwrap_err(), "OriginalMismatch");
        assert_eq!(preview(b"BNEDIT1 0 1 3 1 1\nabcax!").unwrap_err(), "LENGTH");
    }
}
