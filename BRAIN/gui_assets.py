"""Download pinned vision assets without loading weights."""
import hashlib, json, os
from pathlib import Path
from urllib.request import urlopen

root = Path(os.getenv('BRAINNET_GUI_HOME', r'D:\Modelos\GUI-V8'))

def acquire(repo, sha, folder, files, dataset=False):
    base = 'https://huggingface.co/'
    api = 'datasets' if dataset else 'models'
    with urlopen(f'{base}api/{api}/{repo}/revision/{sha}?blobs=true', timeout=45) as r:
        meta = json.load(r)
    if meta['sha'] != sha:
        raise ValueError('revision')
    for name in files:
        entry = next(x for x in meta['siblings'] if x['rfilename']==name)
        dest = root / folder / name
        dest.parent.mkdir(parents=True,exist_ok=True)
        path = dest if dest.exists() else dest.with_suffix(dest.suffix+'.partial')
        if path != dest and (not path.exists() or path.stat().st_size != entry["size"]):
            url = base + ('datasets/' if dataset else '') + f'{repo}/resolve/{sha}/{name}'
            with urlopen(url,timeout=90) as r, path.open('wb') as f:
                while block := r.read(1048576):
                    f.write(block)
        size = path.stat().st_size
        with path.open('rb') as f:
            digest = hashlib.file_digest(f,'sha256').hexdigest()
        valid = (digest == entry['lfs']['sha256'] if 'lfs' in entry else
                 size < 16000000 and hashlib.sha1(f'blob {size}\0'.encode()+path.read_bytes()).hexdigest()==entry['blobId'])
        if not valid or size != entry['size']:
            raise ValueError(name)
        if path != dest:
            path.rename(dest)
        print(name,digest,flush=True)

if __name__ == '__main__':
    acquire('microsoft/OmniParser-v2.0','f55d0750e5b94db2125ef0b45b0fa4a85ddc59b4','OmniParser',
            ['icon_detect_v3/LICENSE','icon_detect_v3/model.pt','icon_detect/LICENSE','icon_detect/model.pt',
             'icon_caption/LICENSE','icon_caption/config.json','icon_caption/generation_config.json','icon_caption/model.safetensors'])
    acquire('OS-Copilot/OS-Atlas-data','e3a4c90c5f6129c25efdaa0671b08a11f7cb8f3f','DATASETS/GUI',
            ['desktop_domain/'+x+'_splited.json' for x in ('linux','macos','windows')],True)

    for model, revision in [('PP-OCRv5_mobile_det','0d63e78e2b680928f6b1747d76a08db6e645efb7'),
                            ('latin_PP-OCRv5_mobile_rec','ab2cd5cc5fa6309be2e5acdfe66eca2c2c127d57')]:
        acquire('PaddlePaddle/'+model,revision,'OCR/'+model,['inference.json','inference.pdiparams','inference.yml','config.json'])
    acquire('microsoft/Florence-2-base','5ca5edf5bd017b9919c05d08aebef5e4c7ac3bac','OmniParser/icon_caption',
            ['preprocessor_config.json','tokenizer.json','tokenizer_config.json','vocab.json'])
    acquire('OS-Copilot/OS-Atlas-Base-4B','67bccd1cb9605c0d514adbbbc1b512d93a09df08','OS-Atlas',
            ['config.json','model.safetensors.index.json','tokenizer.model','tokenizer_config.json','special_tokens_map.json','added_tokens.json','generation_config.json',
             'model-00001-of-00002.safetensors','model-00002-of-00002.safetensors'])
