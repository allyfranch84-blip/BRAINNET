# ==============================================================================
# BRAINNET v8 - CÓRTEX HIPERDIMENSIONAL QUANTIZADO (QFHRR)
# MODULO: qfhrr_core.py
# FUNCAO: Algebra Hiperdimensional Quantizada em 3-bits (Z_8).
#         Consumo de ~3.75 KB por vetor de 10.000D, operado via Look-Up Tables.
# ==============================================================================

from __future__ import annotations

import hashlib
import numpy as np
from typing import List, Optional, Tuple, Sequence

# Tabela de Cossenos pré-computada para Z_8: cos(k * pi / 4)
# k in [0, 1, 2, 3, 4, 5, 6, 7]
COS_LUT_Z8 = np.array([
    1.0,
    0.70710678,
    0.0,
    -0.70710678,
    -1.0,
    -0.70710678,
    0.0,
    0.70710678
], dtype=np.float32)

class QFHRRHyperdimensionalEngine:
    """
    Motor QFHRR de 3 bits.
    Armazena fases em uint8 restritas ao anel modular Z_8 = {0, 1, 2, 3, 4, 5, 6, 7}.
    Elimina números complexos e operações transcendentais em tempo de execução.
    """

    __slots__ = ("dim", "seed", "rng", "lut_cos", "sparsity")

    def __init__(self, dimension: int = 10_000, seed: int = 42, sparsity: float = 0.1) -> None:
        self.dim = int(dimension)
        self.seed = int(seed)
        self.rng = np.random.default_rng(self.seed)
        self.lut_cos = COS_LUT_Z8
        self.sparsity = float(sparsity)

    def generate_vector(self, label: Optional[str] = None) -> np.ndarray:
        """Gera um hipervetor ESPARSO em Z_8 (padrão: 10% das dimensões ativas)."""
        if label is not None:
            digest = hashlib.sha256(label.encode("utf-8")).digest()
            local_seed = int.from_bytes(digest[:8], "little")
            rng = np.random.default_rng(local_seed)
        else:
            rng = self.rng
            
        vec = rng.integers(0, 8, size=self.dim, dtype=np.uint8)
        
        # Cria uma máscara booleana com 10% de True (sparsity)
        mask = rng.random(self.dim) < self.sparsity
        # Zera o restante (dimensões neutras)
        vec[~mask] = 0
        
        return vec

    def bind(self, u: np.ndarray, v: np.ndarray) -> np.ndarray:
        """
        Ligação Não-Linear em Z_8:
        (u + v) mod 8 implementado via bitwise AND (u + v) & 7.
        """
        return np.bitwise_and(u + v, 7).astype(np.uint8)

    def unbind(self, bound: np.ndarray, key: np.ndarray) -> np.ndarray:
        """
        Desassociação em Z_8:
        (bound - key) mod 8 implementado como (bound + 8 - key) & 7.
        """
        return np.bitwise_and(bound + 8 - key, 7).astype(np.uint8)

    def similarity(self, u: np.ndarray, v: np.ndarray) -> float:
        """
        Similaridade de cosseno discreta avaliada por indexação direta na LUT.
        Ignora dimensões onde AMBOS são nulos (0) para não inflar o resultado.
        """
        diff = np.bitwise_and(u + 8 - v, 7)
        # Máscara booleana: True onde pelo menos um dos vetores tem fase ativa
        mask = (u != 0) | (v != 0)
        if not np.any(mask):
            return 1.0 # Dois vetores totalmente vazios são iguais
        return float(np.mean(self.lut_cos[diff][mask]))

    def bundle(self, vectors: Sequence[np.ndarray]) -> np.ndarray:
        """
        Superposição por média fasorial quantizada.
        Ignora as dimensões nulas (0) durante a média para não diluir a fase.
        """
        if not vectors:
            raise ValueError("bundle: lista de vetores vazia")
        if len(vectors) == 1:
            return vectors[0].copy()

        vectors_arr = np.stack(vectors)
        angles = vectors_arr.astype(np.float32) * (np.pi / 4.0)
        
        # Máscara onde os vetores têm fase ativa
        mask = (vectors_arr != 0)
        
        # Acumula apenas os ativos
        sum_cos = np.sum(np.cos(angles) * mask, axis=0)
        sum_sin = np.sum(np.sin(angles) * mask, axis=0)
        
        # Identifica dimensões onde todos os vetores foram nulos
        all_null = ~np.any(mask, axis=0)

        # Determina o ângulo resultante
        mean_angles = np.arctan2(sum_sin, sum_cos)
        mean_angles = np.where(mean_angles < 0, mean_angles + 2 * np.pi, mean_angles)

        # Quantiza de volta para Z_8
        sectors = np.round(mean_angles / (np.pi / 4.0)).astype(np.int32) % 8
        
        # Garante que dimensões mortas continuem mortas (0)
        sectors[all_null] = 0
        return sectors.astype(np.uint8)

    def permute(self, v: np.ndarray, shift: int = 1) -> np.ndarray:
        """Permutação circular para ordenação posicional/sintática."""
        return np.roll(v, int(shift))

    def text_to_hypervector(self, text: str) -> np.ndarray:
        """Tokeniza e cria um bundle espacial de palavras em Z_8."""
        import re
        tokens = re.findall(r"\w+", text.lower())
        if not tokens:
            return self.generate_vector("__EMPTY_TEXT__")
        parts = []
        for pos, tok in enumerate(tokens):
            v_tok = self.generate_vector(tok)
            parts.append(self.permute(v_tok, shift=(pos + 1) % self.dim))
        return self.bundle(parts)

    def fractional_bind(self, v: np.ndarray, alpha: float) -> np.ndarray:
        """Fractional Power Encoding (FPE) em Z_8.
        Rotaciona as fases por um fator contínuo 'alpha' (ex: coordenada X ou Y).
        """
        # Converte a fração contínua para o setor discreto Z_8 mais próximo
        shift = int(round(alpha * 8.0 / (2.0 * np.pi)))
        return (v + shift) % 8

    def pack_to_bits(self, v: np.ndarray) -> bytes:
        """
        Compactação de 3 bits por dimensão:
        Empacota 8 elementos de 3 bits em 3 bytes (24 bits).
        10.000 dimensões cabem em 3.750 bytes.
        """
        flat = v.astype(np.uint32)
        pad_len = (8 - (len(flat) % 8)) % 8
        if pad_len > 0:
            flat = np.pad(flat, (0, pad_len))

        chunks = (flat.reshape(-1, 8) & 7).astype(np.uint8)
        packed = np.empty((len(chunks), 3), dtype=np.uint8)
        packed[:, 0] = chunks[:, 0] | (chunks[:, 1] << 3) | ((chunks[:, 2] & 3) << 6)
        packed[:, 1] = (chunks[:, 2] >> 2) | (chunks[:, 3] << 1) | (chunks[:, 4] << 4) | ((chunks[:, 5] & 1) << 7)
        packed[:, 2] = (chunks[:, 5] >> 1) | (chunks[:, 6] << 2) | (chunks[:, 7] << 5)
        return packed.tobytes()

    def pack_masked_v2(self, phases: np.ndarray, present: np.ndarray) -> bytes:
        """Versioned Z8 values with explicit presence; legacy Z8 stays unchanged."""
        import struct
        phases = np.asarray(phases)
        present = np.asarray(present)
        if phases.shape != (self.dim,) or present.shape != (self.dim,):
            raise ValueError('invalid dimension')
        if phases.dtype.kind not in 'iu' or np.any(phases < 0) or np.any(phases > 7) or present.dtype != np.bool_:
            raise ValueError('invalid phases or presence mask')
        return (struct.pack('<4sIB', b'QF2\0', self.dim, 8) +
                self.pack_to_bits(phases) + np.packbits(present, bitorder='little').tobytes())

    def unpack_masked_v2(self, data: bytes) -> tuple[np.ndarray, np.ndarray]:
        import struct
        if len(data) < 9: raise ValueError('truncated header')
        magic, dim, levels = struct.unpack('<4sIB', data[:9])
        if magic != b'QF2\0' or levels != 8 or dim != self.dim:
            raise ValueError('unsupported representation')
        phase_bytes = ((dim + 7) // 8) * 3
        mask_bytes = (dim + 7) // 8
        if len(data) != 9 + phase_bytes + mask_bytes: raise ValueError('truncated or excess data')
        phases = self.unpack_from_bits(data[9:9+phase_bytes], dim)
        mask = np.unpackbits(np.frombuffer(data[9+phase_bytes:], dtype=np.uint8), bitorder='little')[:dim].astype(bool)
        return phases, mask

    def unpack_from_bits(self, data: bytes, target_dim: int) -> np.ndarray:
        """Desempacota a sequência de 3 bytes para 8 valores de 3 bits."""
        arr = bytearray(data)
        num_chunks = len(arr) // 3
        out = np.empty(num_chunks * 8, dtype=np.uint8)

        for i in range(num_chunks):
            b0, b1, b2 = arr[i*3], arr[i*3 + 1], arr[i*3 + 2]
            idx = i * 8
            out[idx]     = b0 & 0x7
            out[idx + 1] = (b0 >> 3) & 0x7
            out[idx + 2] = ((b0 >> 6) & 0x3) | ((b1 & 0x1) << 2)
            out[idx + 3] = (b1 >> 1) & 0x7
            out[idx + 4] = (b1 >> 4) & 0x7
            out[idx + 5] = ((b1 >> 7) & 0x1) | ((b2 & 0x3) << 1)
            out[idx + 6] = (b2 >> 2) & 0x7
            out[idx + 7] = (b2 >> 5) & 0x7

        return out[:target_dim]



class DensePhaseQuantizer:
    """Dense unit-phasor operations within the existing QFHRR module.

    Unlike legacy sparse Z8, code 0 is a valid phase, not an absent value.
    In-memory codes are uint8; pack() provides actual sub-byte storage.
    Binding/unbinding/rotation use integer arithmetic; similarity uses LUTs.
    Bundling uses integer LUT accumulation and one final real atan2 per
    coordinate. No complex expansion is required for those operations.
    """
    PRECISIONS=(1,2,3,4,6,8)

    def __init__(self, dimension, bits=8):
        if type(dimension) is not int or not 1<=dimension<=16384 or type(bits) is not int or bits not in self.PRECISIONS:
            raise ValueError('INVALID_DENSE_PHASE_CONFIG')
        self.dim=dimension
        self.bits=bits
        self.levels=1<<bits
        self.mask=self.levels-1
        angles=np.arange(self.levels,dtype=np.float64)*(2*np.pi/self.levels)
        self.cos=np.cos(angles).astype(np.float32)
        self.sin=np.sin(angles).astype(np.float32)
        self.cos_int=np.rint(self.cos*16384).astype(np.int32)
        self.sin_int=np.rint(self.sin*16384).astype(np.int32)
        for table in (self.cos,self.sin,self.cos_int,self.sin_int):
            table.setflags(write=False)

    @property
    def packed_bytes(self):
        return (self.dim*self.bits+7)//8

    def _codes(self,v):
        a=np.asarray(v)
        if a.shape!=(self.dim,) or a.dtype!=np.uint8 or np.any(a>self.mask):
            raise ValueError('INVALID_DENSE_PHASE_CODES')
        return a

    def quantize(self,v):
        a=np.asarray(v,dtype=np.complex128)
        if a.shape!=(self.dim,) or not np.isfinite(a).all() or not np.allclose(np.abs(a),1.,atol=1e-4,rtol=0):
            raise ValueError('UNIT_PHASOR_REQUIRED')
        return (np.rint(np.angle(a)*(self.levels/(2*np.pi))).astype(np.int32)&self.mask).astype(np.uint8)

    def reconstruct(self,v):
        a=self._codes(v)
        return (self.cos[a]+1j*self.sin[a]).astype(np.complex64)

    def pack(self,v):
        a=self._codes(v)
        if self.bits==8:
            return a.tobytes()
        planes=((a[:,None]>>np.arange(self.bits,dtype=np.uint8))&1).astype(np.uint8)
        return np.packbits(planes.reshape(-1),bitorder='little').tobytes()

    def unpack(self,payload):
        if not isinstance(payload,bytes) or len(payload)!=self.packed_bytes:
            raise ValueError('INVALID_DENSE_PHASE_PAYLOAD')
        if self.bits==8:
            return np.frombuffer(payload,dtype=np.uint8).copy()
        flat=np.unpackbits(np.frombuffer(payload,dtype=np.uint8),bitorder='little')
        n=self.dim*self.bits
        if np.any(flat[n:]):
            raise ValueError('NONCANONICAL_DENSE_PHASE_PADDING')
        return np.sum(flat[:n].reshape(self.dim,self.bits)<<np.arange(self.bits,dtype=np.uint8),axis=1,dtype=np.uint8)

    def bind(self,u,v):
        return (self._codes(u)+self._codes(v))&self.mask

    def unbind(self,u,v):
        return (self._codes(u)-self._codes(v))&self.mask

    def permute(self,v,shift=1):
        if type(shift) is not int:
            raise ValueError('INVALID_PHASE_SHIFT')
        return np.roll(self._codes(v),shift)

    def similarity(self,u,v):
        delta=(self._codes(u)-self._codes(v))&self.mask
        return float(np.mean(self.cos[delta],dtype=np.float64))

    def _bundle_sum(self,vectors):
        if not isinstance(vectors,(tuple,list)) or not 1<=len(vectors)<=32:
            raise ValueError('INVALID_DENSE_PHASE_BUNDLE')
        x=np.zeros(self.dim,dtype=np.int32)
        y=np.zeros(self.dim,dtype=np.int32)
        for v in vectors:
            a=self._codes(v)
            x+=self.cos_int[a]
            y+=self.sin_int[a]
        return x,y

    def _bundle_codes(self,x,y):
        # Exactly cancelled coordinates have no direction; match the
        # original FHRR's phase-zero convention, not a sparse null marker.
        angle=np.arctan2(y,x)
        return (np.rint(angle*(self.levels/(2*np.pi))).astype(np.int32)&self.mask).astype(np.uint8)

    def bundle(self,vectors):
        if not isinstance(vectors,(tuple,list)) or not 1<=len(vectors)<=32:
            raise ValueError('INVALID_DENSE_PHASE_BUNDLE')
        if len(vectors)==1:
            return self._codes(vectors[0]).copy()
        return self._bundle_codes(*self._bundle_sum(vectors))

    def bundle_with_error_bound(self,vectors):
        """Codes and conservative mean chord-error bound versus raw FHRR.

        Assumes inputs were nearest-phase quantizations of unit phasors
        admitted by quantize(), each used once. Near-zero sums receive
        the worst-case bound 2 rather than an unjustified direction.
        The small slack covers accepted magnitude deviation, LUT and
        float32 accumulation. Not a semantic or multi-stage certificate.
        """
        if not isinstance(vectors,(tuple,list)) or not 1<=len(vectors)<=32:
            raise ValueError('INVALID_DENSE_PHASE_BUNDLE')
        phase_error=2*np.sin(np.pi/(2*self.levels))
        if len(vectors)==1:
            return self._codes(vectors[0]).copy(),float(phase_error+.001)
        x,y=self._bundle_sum(vectors)
        mag=np.hypot(x.astype(np.float64),y.astype(np.float64))/16384.
        delta=len(vectors)*(phase_error+.001)
        # For nonzero sums, normalization is at most 2*delta/|s_quant|.
        # A tiny or cancelled original sum is covered by the cap.
        directional=np.divide(2*delta,mag,out=np.full_like(mag,2.),where=mag>0)
        error=np.minimum(2.,directional+phase_error+.001)
        return self._bundle_codes(x,y),float(np.mean(error))

    def prepare_query(self,q):
        """Full-precision query projected once to real components.

        Unlike quantized/quantized similarity, this does not quantize the
        query a second time. Supports non-unit, nonzero finite queries.
        """
        q=np.asarray(q,dtype=np.complex128)
        if q.shape!=(self.dim,) or not np.isfinite(q).all():
            raise ValueError('INVALID_PHASE_QUERY')
        den=float(np.linalg.norm(q))
        if not np.isfinite(den) or den<=0:
            raise ValueError('INVALID_PHASE_QUERY')
        return (q.real.copy(),q.imag.copy(),den)

    def score_prepared(self,codes,prepared):
        a=self._codes(codes)
        qr,qi,qn=prepared
        if qr.shape!=(self.dim,) or qi.shape!=(self.dim,) or not np.isfinite(qn) or qn<=0:
            raise ValueError('INVALID_PHASE_QUERY')
        # No complex candidate is materialized. LUT values are the same
        # float32 components used by reconstruction; normalize their norm.
        cr,ci=self.cos[a].astype(np.float64),self.sin[a].astype(np.float64)
        den=qn*np.sqrt(np.dot(cr,cr)+np.dot(ci,ci))
        score=(np.dot(qr,cr)+np.dot(qi,ci))/den
        if not np.isfinite(score):
            raise ValueError('INVALID_PHASE_SCORE')
        return float(np.clip(score,-1.,1.))

    @classmethod
    def choose_precision(cls,v,*,max_relative_error=.015,min_cosine=.9999):
        """Smallest admitted precision on this individual vector.

        A local reconstruction certificate, not a semantic or compositional
        guarantee. Refuse if even 8-bit fails. No storage side effects.
        """
        if not 0<=max_relative_error<=.5 or not .8<=min_cosine<=1.:
            raise ValueError('INVALID_PHASE_POLICY')
        a=np.asarray(v,dtype=np.complex128)
        if a.ndim!=1:
            raise ValueError('INVALID_DENSE_PHASE_VECTOR')
        for bits in cls.PRECISIONS:
            codec=cls(len(a),bits)
            codes=codec.quantize(a)
            b=codec.reconstruct(codes).astype(np.complex128)
            den=float(np.linalg.norm(a)*np.linalg.norm(b))
            err=float(np.linalg.norm(a-b)/np.linalg.norm(a))
            cos=float(np.clip(np.vdot(a,b).real/den,-1.,1.))
            if err<=max_relative_error and cos>=min_cosine:
                return codec,codes,{'bits':bits,'relative_error':err,'cosine':cos,
                                    'packed_bytes':codec.packed_bytes,'action_authorized':False}
        raise ValueError('PHASE_FIDELITY_UNAVAILABLE')
