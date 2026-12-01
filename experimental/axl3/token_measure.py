"""Measure complete unpadded strings, independent of saved inference settings."""


def load_full_text_tokenizer(path):
    # Keep tokenizers optional for byte-only studies and standard-library tests.
    from tokenizers import Tokenizer

    tokenizer = Tokenizer.from_file(str(path))
    tokenizer.no_padding()
    tokenizer.no_truncation()
    return tokenizer
