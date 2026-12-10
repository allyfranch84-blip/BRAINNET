//! Experimental masked candidate retrieval. No persistence, planning or action.
use numpy::{Complex32, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

/// Caller must exclude ALL concurrent writers, including NumPy/native aliases.
/// Keep the GIL in v1; read-only borrow alone cannot synchronize foreign writes.
/// No matrix allocation. O(number of candidates) output. Uncertainty requests
/// the reference backend; the numerical guard is experimental, not a proof
/// of equality across all BLAS implementations.
#[pyfunction]
fn masked_candidates(
    matrix: PyReadonlyArray2<'_, Complex32>,
    query: PyReadonlyArray1<'_, Complex32>,
    eligible: PyReadonlyArray1<'_, bool>,
) -> PyResult<(Vec<usize>, Vec<f32>, bool)> {
    let shape = matrix.shape();
    let (n, d) = (shape[0], shape[1]);
    if !(1..=10000).contains(&d) || query.shape()[0] != d || eligible.shape()[0] != n {
        return Err(PyValueError::new_err("invalid shape"));
    }
    let m = matrix.as_slice().map_err(|_| PyValueError::new_err("matrix must be contiguous"))?;
    let q = query.as_slice().map_err(|_| PyValueError::new_err("query must be contiguous"))?;
    let mask = eligible.as_slice().map_err(|_| PyValueError::new_err("mask must be contiguous"))?;
    let mut ids = Vec::new();
    let mut scores = Vec::new();
    let uncertain = || Ok((Vec::new(), Vec::new(), true));
    if q.iter().any(|v| !v.re.is_finite() || !v.im.is_finite()) {
        return uncertain();
    }
    for (i, (row, &valid)) in m.chunks_exact(d).zip(mask.iter()).enumerate() {
        if !valid {
            continue;
        }
        let mut total = 0.0_f64;
        let mut magnitude = 0.0_f64;
        for (a, b) in row.iter().zip(q) {
            let x = f64::from(a.re) * f64::from(b.re);
            let y = f64::from(a.im) * f64::from(b.im);
            total += x + y;
            magnitude += x.abs() + y.abs();
        }
        // Avoid treating float32 overflow or cancellation near the cutoff as fact.
        // The conservative guard may route many boundary cases back to NumPy.
        if !total.is_finite() || !magnitude.is_finite() || magnitude > f64::from(f32::MAX) {
            return uncertain();
        }
        let score = total / d as f64;
        let guard = (4.0 * d as f64 * f64::from(f32::EPSILON))
            * (magnitude / d as f64) + 1.0e-6;
        if (score - 0.70).abs() <= guard {
            return uncertain();
        }
        if score >= 0.70 {
            ids.push(i);
            scores.push(score as f32);
        }
    }
    Ok((ids, scores, false))
}

#[pymodule(gil_used = true)]
fn brainnet_native_experiment(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add("API_VERSION", 1)?;
    m.add_function(wrap_pyfunction!(masked_candidates, m)?)?;
    Ok(())
}
