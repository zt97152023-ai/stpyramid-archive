# Binary matrix transfer only. BPCells reads/writes the compressed sparse matrix.
args <- commandArgs(trailingOnly=TRUE)
suppressPackageStartupMessages(library(Matrix))
suppressPackageStartupMessages(library(BPCells))
stopifnot(as.character(packageVersion("BPCells")) == "0.3.1")
if (args[1]=="encode") {
  h <- file(args[2],"rb")
  z <- readBin(h,"integer",3,size=4,endian="little")
  n <- z[1]
  g <- z[2]
  nz <- z[3]
  p <- readBin(h,"integer",n+1L,size=4,endian="little")
  i <- readBin(h,"integer",nz,size=4,endian="little")
  x <- readBin(h,"double",nz,size=8,endian="little")
  stopifnot(length(x)==nz, p[n+1L]==nz,length(readBin(h,"raw",1L))==0)
  close(h)
  y <- new("dgCMatrix",Dim=as.integer(c(g,n)), p=p,i=i,x=x)
  validObject(y)
  y <- BPCells::convert_matrix_type(as(y,"IterableMatrix"),"uint32_t")
  timer <- proc.time()[["elapsed"]]
  mat <- BPCells::write_matrix_dir(y,args[3],compress=TRUE,overwrite=FALSE)
  took <- proc.time()[["elapsed"]]-timer
  stopifnot(BPCells::storage_order(mat)=="col",all(dim(mat)==c(g,n)))
} else {
  stopifnot(args[1]=="decode")
  timer <- proc.time()[["elapsed"]]
  z <- BPCells::open_matrix_dir(args[2])
  stopifnot(BPCells::storage_order(z)=="col",BPCells::matrix_type(z)=="uint32_t")
  m <- as(z,"dgCMatrix")
  took <- proc.time()[["elapsed"]]-timer
  h <- file(args[3],"wb")
  writeBin(as.integer(c(ncol(m),nrow(m),length(m@x))),h,size=4,endian="little")
  writeBin(m@p,h,size=4,endian="little")
  writeBin(m@i,h,size=4,endian="little")
  writeBin(m@x,h,size=8,endian="little")
  close(h)
}
writeLines(sprintf("%.9f",took),args[4],useBytes=TRUE)
