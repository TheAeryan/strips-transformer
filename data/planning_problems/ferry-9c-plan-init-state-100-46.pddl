;;; Ferry problem

(define (problem ferry-9c-plan-init-state-100-46)
(:domain ferry)

(:objects 
c0 c1 c2 c3 c4 c5 c6 c7 c8 - car
          p0 p1 p2 p3 p4 p5 p6 p7 - port)

(:init
    (empty)
    (at c0 p6)
    (at c1 p3)
    (at c2 p2)
    (at c3 p7)
    (at c4 p5)
    (at c5 p5)
    (at c6 p3)
    (at c7 p4)
    (at c8 p1)
    (at-ferry p5)
)

(:goal
    (and
        (at c0 p7)
        (at c1 p3)
        (at c2 p1)
        (at c3 p5)
        (at c4 p2)
        (at c5 p1)
        (at c6 p2)
        (at c7 p0)
        (at c8 p3)
    )
)
)
