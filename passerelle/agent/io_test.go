package main

import "io"

func io2(a, b io.Writer) io.Writer { return io.MultiWriter(a, b) }
