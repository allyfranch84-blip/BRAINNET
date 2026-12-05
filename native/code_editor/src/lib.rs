//! First native BRAINNET editor core: deterministic, revision-checked text
//! transactions. No I/O, shell, subprocess, network, LLM or unsafe code.
//! Not yet a graphical editor or a language parser.
#![forbid(unsafe_code)]

pub const MAX_BUFFER_BYTES: usize = 1024 * 1024;
pub const MAX_EDITS: usize = 128;
const MAX_HISTORY: usize = 16;

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Edit {
    /// UTF-8 byte offsets in the original revision (not UTF-16 indices).
    pub start: usize,
    pub end: usize,
    /// Must exactly match the original bytes in the range.
    pub expected: String,
    pub replacement: String,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum EditError {
    StaleRevision,
    InvalidRange,
    InvalidUtf8Boundary,
    OriginalMismatch,
    Overlap,
    TooLarge,
    InvalidEditCount,
    NoChange,
    NoUndo,
    NoRedo,
    RevisionExhausted,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Preview {
    pub base_revision: u64,
    pub text: String,
    pub edit_count: usize,
}

pub struct Editor {
    text: String,
    revision: u64,
    undo: Vec<String>,
    redo: Vec<String>,
}

impl Editor {
    pub fn new(text: String) -> Result<Self, EditError> {
        if text.len() > MAX_BUFFER_BYTES {
            return Err(EditError::TooLarge);
        }
        Ok(Self { text, revision: 0, undo: Vec::new(), redo: Vec::new() })
    }

    pub fn text(&self) -> &str {
        &self.text
    }

    pub fn revision(&self) -> u64 {
        self.revision
    }

    fn check_revision(&self, expected: u64) -> Result<(), EditError> {
        if self.revision != expected {
            return Err(EditError::StaleRevision);
        }
        Ok(())
    }

    fn next_revision(&self) -> Result<u64, EditError> {
        self.revision.checked_add(1).ok_or(EditError::RevisionExhausted)
    }

    /// Pure preview. Edits refer to one original revision, regardless of
    /// their order in the submitted batch. Invalid batches do not mutate.
    pub fn preview(&self, expected: u64, edits: &[Edit]) -> Result<Preview, EditError> {
        self.check_revision(expected)?;
        if edits.is_empty() || edits.len() > MAX_EDITS {
            return Err(EditError::InvalidEditCount);
        }
        let mut order: Vec<&Edit> = edits.iter().collect();
        order.sort_by_key(|e| (e.start, e.end));

        let mut previous: Option<&Edit> = None;
        let mut removed = 0usize;
        let mut inserted = 0usize;
        for edit in &order {
            if edit.start > edit.end || edit.end > self.text.len() {
                return Err(EditError::InvalidRange);
            }
            if !self.text.is_char_boundary(edit.start) || !self.text.is_char_boundary(edit.end) {
                return Err(EditError::InvalidUtf8Boundary);
            }
            if &self.text[edit.start..edit.end] != edit.expected.as_str() {
                return Err(EditError::OriginalMismatch);
            }
            if let Some(prev) = previous {
                // Two insertions (or a replacement and insertion) at the
                // same start are ambiguous. Adjacent ranges are permitted.
                if edit.start < prev.end || edit.start == prev.start {
                    return Err(EditError::Overlap);
                }
            }
            previous = Some(edit);
            removed = removed.checked_add(edit.end - edit.start).ok_or(EditError::TooLarge)?;
            inserted = inserted.checked_add(edit.replacement.len()).ok_or(EditError::TooLarge)?;
            if inserted > MAX_BUFFER_BYTES {
                return Err(EditError::TooLarge);
            }
        }

        let size = self.text.len().checked_sub(removed)
            .and_then(|n| n.checked_add(inserted))
            .ok_or(EditError::TooLarge)?;
        if size > MAX_BUFFER_BYTES {
            return Err(EditError::TooLarge);
        }
        let mut candidate = String::with_capacity(size);
        let mut cursor = 0;
        for edit in order {
            candidate.push_str(&self.text[cursor..edit.start]);
            candidate.push_str(&edit.replacement);
            cursor = edit.end;
        }
        candidate.push_str(&self.text[cursor..]);
        if candidate == self.text {
            return Err(EditError::NoChange);
        }
        Ok(Preview { base_revision: expected, text: candidate, edit_count: edits.len() })
    }

    /// Revalidate the full transaction, then apply exactly once in memory.
    pub fn apply(&mut self, expected: u64, edits: &[Edit]) -> Result<u64, EditError> {
        let preview = self.preview(expected, edits)?;
        let next = self.next_revision()?;
        let old = std::mem::replace(&mut self.text, preview.text);
        push_bounded(&mut self.undo, old);
        self.redo.clear();
        self.revision = next;
        Ok(next)
    }

    pub fn undo(&mut self, expected: u64) -> Result<u64, EditError> {
        self.check_revision(expected)?;
        let next = self.next_revision()?;
        let old = self.undo.pop().ok_or(EditError::NoUndo)?;
        let current = std::mem::replace(&mut self.text, old);
        push_bounded(&mut self.redo, current);
        self.revision = next;
        Ok(next)
    }

    pub fn redo(&mut self, expected: u64) -> Result<u64, EditError> {
        self.check_revision(expected)?;
        let next = self.next_revision()?;
        let future = self.redo.pop().ok_or(EditError::NoRedo)?;
        let current = std::mem::replace(&mut self.text, future);
        push_bounded(&mut self.undo, current);
        self.revision = next;
        Ok(next)
    }
}

fn push_bounded(stack: &mut Vec<String>, value: String) {
    if stack.len() >= MAX_HISTORY {
        stack.remove(0);
    }
    stack.push(value);
}

#[cfg(test)]
mod tests {
    use super::*;

    fn edit(start: usize, end: usize, expected: &str, replacement: &str) -> Edit {
        Edit { start, end, expected: expected.into(), replacement: replacement.into() }
    }

    #[test]
    fn preview_apply_two_disjoint_edits_and_preserve_other_bytes() {
        let mut editor = Editor::new("fn a() { 1 }\r\nfn b() { 2 }\r\n".into()).unwrap();
        let a = editor.text().find('1').unwrap();
        let b = editor.text().find('2').unwrap();
        let batch = [edit(b, b+1, "2", "20"), edit(a, a+1, "1", "10")];
        let preview = editor.preview(0, &batch).unwrap();
        assert_eq!(preview.text, "fn a() { 10 }\r\nfn b() { 20 }\r\n");
        assert_eq!(editor.revision(), 0);
        assert_eq!(editor.apply(0, &batch), Ok(1));
        assert_eq!(editor.text(), preview.text.as_str());
    }

    #[test]
    fn stale_revision_cannot_replay_an_edit() {
        let mut editor = Editor::new("abc".into()).unwrap();
        let batch = [edit(0, 1, "a", "x")];
        assert_eq!(editor.apply(0, &batch), Ok(1));
        assert_eq!(editor.apply(0, &batch), Err(EditError::StaleRevision));
        assert_eq!(editor.text(), "xbc");
    }

    #[test]
    fn unicode_byte_boundaries() {
        let mut editor = Editor::new("ação".into()).unwrap();
        assert_eq!(editor.apply(0, &[edit(2, 3, "", "x")]), Err(EditError::InvalidUtf8Boundary));
        assert_eq!(editor.apply(0, &[edit(1, 3, "ç", "c")]), Ok(1));
        assert_eq!(editor.text(), "acão");
    }

    #[test]
    fn batch_with_invalid_original_is_atomic() {
        let mut editor = Editor::new("abc".into()).unwrap();
        assert_eq!(editor.apply(0, &[edit(0,1,"a","x"),edit(2,3,"d","y")]),
                   Err(EditError::OriginalMismatch));
        assert_eq!(editor.text(), "abc");
        assert_eq!(editor.revision(), 0);
        assert_eq!(editor.undo(0), Err(EditError::NoUndo));
    }

    #[test]
    fn overlapping_or_ambiguous_ranges_rejected() {
        let mut editor = Editor::new("abc".into()).unwrap();
        assert_eq!(editor.apply(0, &[edit(0,2,"ab","x"),edit(1,3,"bc","y")]),
                   Err(EditError::Overlap));
        assert_eq!(editor.apply(0, &[edit(1,1,"","x"),edit(1,1,"","y")]),
                   Err(EditError::Overlap));
        assert_eq!(editor.text(), "abc");
    }

    #[test]
    fn undo_redo_are_new_revisions_and_new_edit_invalidates_redo() {
        let mut editor = Editor::new("abc".into()).unwrap();
        assert_eq!(editor.apply(0, &[edit(0,1,"a","x")]), Ok(1));
        assert_eq!(editor.undo(1), Ok(2));
        assert_eq!(editor.text(), "abc");
        assert_eq!(editor.redo(1), Err(EditError::StaleRevision));
        assert_eq!(editor.redo(2), Ok(3));
        assert_eq!(editor.text(), "xbc");
        assert_eq!(editor.undo(3), Ok(4));
        assert_eq!(editor.apply(4, &[edit(2,3,"c","z")]), Ok(5));
        assert_eq!(editor.redo(5), Err(EditError::NoRedo));
        assert_eq!(editor.text(), "abz");
    }

    #[test]
    fn no_change_and_size_limits() {
        let mut editor = Editor::new("a".into()).unwrap();
        assert_eq!(editor.apply(0, &[edit(0,1,"a","a")]), Err(EditError::NoChange));
        let huge = "b".repeat(MAX_BUFFER_BYTES);
        assert_eq!(editor.apply(0, &[edit(1,1,"",&huge)]), Err(EditError::TooLarge));
        assert_eq!(editor.revision(), 0);
    }

    #[test]
    fn bounded_history_and_insert_delete() {
        let mut editor = Editor::new(String::new()).unwrap();
        for revision in 0..(MAX_HISTORY as u64 + 1) {
            let end = editor.text().len();
            assert_eq!(editor.apply(revision, &[edit(end,end,"","x")]), Ok(revision+1));
        }
        for _ in 0..MAX_HISTORY {
            let rev = editor.revision();
            assert_eq!(editor.undo(rev), Ok(rev+1));
        }
        assert_eq!(editor.text(), "x");
        assert_eq!(editor.undo(editor.revision()), Err(EditError::NoUndo));
        assert_eq!(editor.apply(editor.revision(), &[edit(0,1,"x","")]), Ok(34));
        assert_eq!(editor.text(), "");
    }
}
