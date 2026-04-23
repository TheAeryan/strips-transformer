;;; Logistics problem (3 cities), small

(define (problem logistics-3c)
(:domain logistics)

(:objects c0 c1 c2 - city
          a0 a1 a2 - airport
          l00 l10 l20 - location
          t0 t1 t2 - truck
          ap0 - airplane
          p0 p1 - package)

(:init
    (at p0 a0)
    (at p0 a1)
    (at p0 a2)
    (at p0 l00)
    (at p0 l10)
    (at p0 l20)
    (at p1 a0)
    (at p1 a1)
    (at p1 a2)
    (at p1 l00)
    (at p1 l10)
    (at p1 l20)
)

(:goal
    (and)
)
)
