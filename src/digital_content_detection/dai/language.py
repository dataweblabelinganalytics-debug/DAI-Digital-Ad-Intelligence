import re
from pathlib import Path

WORDS=dict(zip("आज दिल्ली में बारिश हुई है और की के से पर को एक दो तीन सबसे का तक अब भी बाद जारी हैं".split(),
               "Aaj Dilli mein baarish hui hai aur ki ke se par ko ek do teen sabse ka tak ab bhi baad jaari hain".split()))
LETTERS=dict(zip("अआइईउऊऋएऐओऔकखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहड़",
                 "a aa i ee u oo ri e ai o au k kh g gh ng ch chh j jh ny t th d dh n t th d dh n p ph b bh m y r l v sh sh s h d ~".split()))
SIGNS=dict(zip("ािीुूृेैोौंँः्","aa i ee u oo ri e ai o au n n h _".split()))
SIGNS.update(dict(zip("०१२३४५६७८९।","0123456789.")))


def render(raw):
    uncertain = '�' in raw
    def word(match):
        nonlocal uncertain
        value=match.group()
        if value in WORDS:
            return WORDS[value]
        uncertain=True
        out=''
        for i,ch in enumerate(value):
            out+=LETTERS.get(ch,SIGNS.get(ch,'?')).replace('_','').replace('~','')
            if 'क'<=ch<='ह' and i+1<len(value) and value[i+1] in LETTERS:
                out+='a'
        return out
    roman=re.sub('[ऀ-ॿ]+',word,raw)
    return dict(original=raw,rendering=roman,review=uncertain)


class LocalVectors:
    """Use pinned cached ONNX and tokenizer without any model hub clients."""
    def __init__(self,cfg):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        relative=Path('models--'+cfg['model'].replace('/','--'))/'snapshots'/cfg['model_revision']
        roots=[cfg['model_cache_directory']/relative,Path.home()/'.cache/huggingface/hub'/relative]
        def locate(name):
            return str(next(p/name for p in roots if (p/name).is_file()))
        self.tokenizer=Tokenizer.from_file(locate('tokenizer.json'))
        self.tokenizer.enable_truncation(128)
        self.tokenizer.enable_padding()
        options=ort.SessionOptions()
        options.intra_op_num_threads=2
        self.session=ort.InferenceSession(locate('onnx/model.onnx'),options,providers=['CPUExecutionProvider'])

    def encode(self,texts):
        import numpy as np
        result=[]
        for i in range(0,len(texts),8):
            tokens=self.tokenizer.encode_batch(texts[i:i+8])
            ids=np.array([t.ids for t in tokens],dtype=np.int64)
            mask=np.array([t.attention_mask for t in tokens],dtype=np.int64)
            values=dict(input_ids=ids,attention_mask=mask,token_type_ids=np.zeros_like(ids))
            hidden=self.session.run(None,{v.name:values[v.name] for v in self.session.get_inputs()})[0]
            result.extend(((hidden*mask[:,:,None]).sum(1)/mask.sum(1)[:,None]).tolist())
        return result
