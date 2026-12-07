"""Hash NT canónico por ordenação externa, com memória limitada.

Mesmo contrato de projection_bytes do produtor 4F; não modifica o produtor
nem os ficheiros. Cada linha, incluindo duplicadas, entra no SHA256.
"""
from contextlib import ExitStack
from hashlib import sha256
from heapq import merge
from pathlib import Path
from tempfile import TemporaryDirectory
from rdflib import BNode


class _SortedLines:
    def __init__(self, directory, chunk_bytes):
        if chunk_bytes < 1:
            raise ValueError('Limite de bloco inválido.')
        self.directory=Path(directory)
        self.limit=chunk_bytes
        self.lines=[]
        self.size=0
        self.files=[]

    def write(self, data):
        # NTSerializer escreve uma linha inteira em cada write.
        for line in data.splitlines(keepends=True):
            self.lines.append(line)
            self.size+=len(line)
        if self.size>=self.limit:
            self._flush()
        return len(data)

    def _flush(self):
        if not self.lines:
            return
        self.lines.sort()
        path=self.directory/f'{len(self.files):06d}.nt'
        with path.open('wb') as stream:
            stream.writelines(self.lines)
        self.files.append(path)
        self.lines.clear()
        self.size=0

    def finish(self):
        h=sha256()
        if not self.files:
            for line in sorted(self.lines):
                h.update(line)
            return h.hexdigest()
        self._flush()
        # Limitar descritores abertos também em pacotes maiores.
        files=self.files
        level=0
        while len(files)>64:
            next_files=[]
            for start in range(0,len(files),64):
                group=files[start:start+64]
                target=self.directory/f'merge-{level}-{start}.nt'
                with ExitStack() as stack, target.open('wb') as out:
                    streams=[stack.enter_context(path.open('rb')) for path in group]
                    out.writelines(merge(*streams))
                for path in group:
                    path.unlink()
                next_files.append(target)
            files=next_files
            level+=1
        with ExitStack() as stack:
            streams=[stack.enter_context(path.open('rb')) for path in files]
            for line in merge(*streams):
                h.update(line)
        return h.hexdigest()


def graph_hash(graph, *, chunk_bytes=32*1024*1024):
    if any(isinstance(v,BNode) for triple in graph for v in triple):
        raise ValueError('Projeção com nós anónimos: não é possível assinar o âmbito de forma estável.')
    with TemporaryDirectory(prefix='ads-qualidade-nt-') as tmp:
        sink=_SortedLines(tmp,chunk_bytes)
        graph.serialize(destination=sink,format='nt',encoding='utf-8')
        return sink.finish()


def file_hash(path, *, chunk_bytes=32*1024*1024):
    with TemporaryDirectory(prefix='ads-qualidade-nt-') as tmp:
        sink=_SortedLines(tmp,chunk_bytes)
        with Path(path).open('rb') as stream:
            for line in stream:
                # Manter a semântica de sorted(stream), incluindo linhas repetidas.
                sink.lines.append(line)
                sink.size+=len(line)
                if sink.size>=sink.limit:
                    sink._flush()
        return sink.finish()
