# -*- coding: utf-8 -*-
# @Author: Lennart Keidel
# @Date:   2019-12-04 16:16:21
# @Last Modified by:   Lennart Keidel
# @Last Modified time: 2019-12-04 16:16:21
from dbpf.dbpf_parser import DBPFParser
from dbpf.dbpf_writer import DBPFWriter

TYPICAL_RANDOM_READ_SSD_PER_SECOND = 552000000  # 552 MB/s


class DBPFConverter:
    def __init__(self, package_name, extension, cpu_cores, progress=None):
        """Descompacta `package_name.extension` e grava `package_name-N-converted.extension`.

        progress: funcao opcional chamada com um texto curto a cada etapa.
        Cada pedaco de saida tem ate ~1,2 GB (por isso existem os -1, -2...).
        """
        progress = progress or (lambda stage: None)
        self.package_name = package_name
        self.extension = extension
        self.output_files = []
        self.dbpf_parser = DBPFParser(package_name, extension, cpu_cores, progress)
        dbpf_header, splits, datas = self.dbpf_parser.read_package()
        count = 0
        while count < len(splits) - 1:
            progress("stage:write|{}|{}".format(count + 1, len(splits) - 1))
            self.dbpf_writer = DBPFWriter(package_name + "-{}".format(count), extension, dbpf_header, splits[count], splits[count + 1])
            self.dbpf_writer.prepare_resources()

            # Cada entrada do indice tem 32 bytes; o indice comeca com 4 bytes
            self.dbpf_writer.write_header(splits[count + 1] - splits[count], 32 * len(self.dbpf_writer.index_header) + 4)
            for idx in range(splits[count], splits[count + 1]):
                self.dbpf_writer.write_resource_data(datas[idx])
            self.dbpf_writer.write_index()
            self.dbpf_writer.byteWriter.close_file()
            self.output_files.append(self.dbpf_writer.byteWriter.filepath)
            count += 1

if __name__ == "__main__":
    import cProfile
    from glob import glob
    pr = cProfile.Profile()
    pr.enable()
    files = glob("C:\\Users\\Theo\\Documents\\Converted Files\\*.package")
    for file in files:
        if file.endswith(".objectCache"):
            dbpf_converter = DBPFConverter(file.split(".objectCache")[0], "objectCache", 8)
        elif file.endswith(".package"):
            dbpf_converter = DBPFConverter(file.split(".package")[0], "package", 8)
        else:
            raise Exception("File not recognized")
    pr.disable()

    import pstats
    stats = pstats.Stats(pr).sort_stats('cumtime')
    stats.print_stats()