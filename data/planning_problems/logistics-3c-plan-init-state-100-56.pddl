;;; Logistics problem (3 cities), small

(define (problem logistics-3c-plan-init-state-100-56)
(:domain logistics)

(:objects c0 c1 c2 - city
          a0 a1 a2 - airport
          l00 l10 l20 - location
          t0 t1 t2 - truck
          ap0 - airplane
          p0 p1 - package)

(:init
    (in-city a0 c0)
    (in-city l00 c0)
    (in-city a1 c1)
    (in-city l10 c1)
    (in-city a2 c2)
    (in-city l20 c2)

    (at t0 a0)
    (at t1 l10)
    (at t2 l20)

    (at ap0 a1)

    (at p0 l20)
    (at p1 l00)
)

(:goal
    (and
        (at p0 l10)
        (at p1 l20)
    )
)
)
